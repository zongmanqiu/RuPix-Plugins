//! RuPix 编辑型参考插件：读宿主整图、反转 RGB、新建共享内存回写。
//!
//! 不旋转朝向、不写文件、不联网。回帧后保持映射存活到宿主关闭管道，避免宿主还没拷完
//! 像素时映射先消失（协议 v1 §7 的时序铁律）。

use std::fs::{File, OpenOptions};
use std::io::{self, stdin, stdout, Read, Write};
use std::time::{SystemTime, UNIX_EPOCH};

use serde_json::{json, Value};

mod protocol;
mod shm;

use protocol::{arg_value, read_frame, write_frame};
use shm::{create_rgba, read_mapping};

struct LocalStdio;

impl Read for LocalStdio {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        stdin().read(buf)
    }
}

impl Write for LocalStdio {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        stdout().write(buf)
    }

    fn flush(&mut self) -> io::Result<()> {
        stdout().flush()
    }
}

enum Stream {
    Local(LocalStdio),
    Pipe(File),
}

impl Read for Stream {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        match self {
            Self::Local(s) => s.read(buf),
            Self::Pipe(s) => s.read(buf),
        }
    }
}

impl Write for Stream {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        match self {
            Self::Local(s) => s.write(buf),
            Self::Pipe(s) => s.write(buf),
        }
    }

    fn flush(&mut self) -> io::Result<()> {
        match self {
            Self::Local(s) => s.flush(),
            Self::Pipe(s) => s.flush(),
        }
    }
}

fn main() {
    if let Err(e) = run() {
        eprintln!("rupix sdk template editor: {e}");
        std::process::exit(2);
    }
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().collect();
    let protocol = arg_value(&args, "--rupix-protocol").unwrap_or("1");
    if protocol != "1" && protocol != "2" {
        return Err(format!("unsupported protocol {protocol}"));
    }
    let local_stdio = args.iter().any(|arg| arg == "--rupix-local-stdio");
    let mut stream = if local_stdio {
        Stream::Local(LocalStdio)
    } else {
        let pipe = arg_value(&args, "--rupix-pipe").ok_or("missing --rupix-pipe")?;
        Stream::Pipe(
            OpenOptions::new()
                .read(true)
                .write(true)
                .open(pipe)
                .map_err(|e| format!("open pipe failed: {e}"))?,
        )
    };
    let body = read_frame(&mut stream)?;
    let request: Value = serde_json::from_slice(&body).map_err(|e| format!("request JSON: {e}"))?;
    let response = build_response(&request)?;
    let bytes = serde_json::to_vec(&response).map_err(|e| format!("response JSON: {e}"))?;
    write_frame(&mut stream, &bytes)?;
    let mut sink = [0u8; 64];
    while stream.read(&mut sink).unwrap_or(0) > 0 {}
    Ok(())
}

fn invert(mut rgba: Vec<u8>) -> Vec<u8> {
    for pixel in rgba.chunks_exact_mut(4) {
        pixel[0] = 255 - pixel[0];
        pixel[1] = 255 - pixel[1];
        pixel[2] = 255 - pixel[2];
    }
    rgba
}

fn response_protocol(request: &Value) -> u64 {
    request.get("protocol").and_then(Value::as_u64).unwrap_or(1)
}

fn build_response(request: &Value) -> Result<Value, String> {
    if let Some(action) = request.get("action").and_then(Value::as_str) {
        if action != "run" {
            return Ok(
                json!({"protocol":response_protocol(request),"ok":false,"error":format!("不支持的 action：{action}")}),
            );
        }
    }
    let Some(name) = request
        .get("image")
        .and_then(|image| image.get("name"))
        .and_then(Value::as_str)
    else {
        return Ok(
            json!({"protocol":response_protocol(request),"ok":false,"error":"请求里没有整图像素：编辑型需要宿主下发 image，请换一张未超像素闸的图。"}),
        );
    };
    let src = read_mapping(name)?;
    let out_rgba = invert(src.rgba);
    let stamp = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis();
    let out_name = format!(
        "Local\\rupix-ext-template-edit-{}-{stamp}",
        std::process::id()
    );
    let width = u32::try_from(src.width).map_err(|_| "宽度超出协议上限".to_string())?;
    let height = u32::try_from(src.height).map_err(|_| "高度超出协议上限".to_string())?;
    let mapping = create_rgba(&out_name, width, height, &out_rgba)?;
    // 进程退出才释放：宿主必须在回帧后、管道关闭前拷走像素。
    std::mem::forget(mapping);
    Ok(json!({
        "protocol": response_protocol(request),
        "ok": true,
        "image": {"name": out_name, "width": width, "height": height, "stride": width * 4}
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn invert_keeps_alpha() {
        assert_eq!(invert(vec![0, 128, 255, 64]), vec![255, 127, 0, 64]);
    }

    #[test]
    fn unknown_action_and_missing_image_are_explicit() {
        let r = build_response(&json!({"protocol":1,"action":"settings"})).expect("response");
        assert_eq!(r["ok"], json!(false));
        let r = build_response(&json!({"protocol":1})).expect("response");
        assert_eq!(r["ok"], json!(false));
    }

    #[test]
    fn failure_responses_follow_request_protocol() {
        let r = build_response(&json!({"protocol":2,"action":"settings"})).expect("response");
        assert_eq!(r["ok"], json!(false));
        assert_eq!(r["protocol"], json!(2));

        let r = build_response(&json!({"protocol":2})).expect("response");
        assert_eq!(r["ok"], json!(false));
        assert_eq!(r["protocol"], json!(2));

        let r = build_response(&json!({"protocol":1})).expect("response");
        assert_eq!(r["ok"], json!(false));
        assert_eq!(r["protocol"], json!(1));
    }
}
