//! 协议 v1/v2 共用的长度前缀帧；与 protocol/protocol-v1.md §1 逐字节一致。

use std::io::{Read, Write};

pub const MAX_FRAME: usize = 16 * 1024 * 1024;

pub fn arg_value<'a>(args: &'a [String], key: &str) -> Option<&'a str> {
    let mut it = args.iter();
    while let Some(arg) = it.next() {
        if arg == key {
            return it.next().map(String::as_str);
        }
        if let Some(value) = arg
            .strip_prefix(key)
            .and_then(|rest| rest.strip_prefix('='))
        {
            return Some(value);
        }
    }
    None
}

pub fn read_frame(stream: &mut impl Read) -> Result<Vec<u8>, String> {
    let mut len = [0u8; 4];
    stream
        .read_exact(&mut len)
        .map_err(|e| format!("read frame length failed: {e}"))?;
    let len = u32::from_le_bytes(len) as usize;
    if len > MAX_FRAME {
        return Err(format!("frame too large: {len}"));
    }
    let mut body = vec![0u8; len];
    stream
        .read_exact(&mut body)
        .map_err(|e| format!("read frame body failed: {e}"))?;
    Ok(body)
}

pub fn write_frame(stream: &mut impl Write, body: &[u8]) -> Result<(), String> {
    if body.len() > MAX_FRAME {
        return Err(format!("frame too large: {}", body.len()));
    }
    stream
        .write_all(&(body.len() as u32).to_le_bytes())
        .and_then(|()| stream.write_all(body))
        .and_then(|()| stream.flush())
        .map_err(|e| format!("write frame failed: {e}"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frame_round_trip_and_lying_length() {
        let mut buf = Vec::new();
        write_frame(&mut buf, "中文帧".as_bytes()).expect("write");
        assert_eq!(
            read_frame(&mut std::io::Cursor::new(&buf[..])).expect("read"),
            "中文帧".as_bytes()
        );
        let mut bad = ((MAX_FRAME + 1) as u32).to_le_bytes().to_vec();
        bad.push(0);
        assert!(read_frame(&mut std::io::Cursor::new(&bad[..]))
            .unwrap_err()
            .contains("frame too large"));
    }

    #[test]
    fn both_launch_arg_forms_are_accepted() {
        let args = vec![
            "template.exe".to_string(),
            "--rupix-pipe".to_string(),
            "pipe-name".to_string(),
            "--rupix-protocol=2".to_string(),
        ];
        assert_eq!(arg_value(&args, "--rupix-pipe"), Some("pipe-name"));
        assert_eq!(arg_value(&args, "--rupix-protocol"), Some("2"));
    }
}
