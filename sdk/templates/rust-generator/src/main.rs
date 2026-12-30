//! RuPix generator 参考骨架：声明一次运行参数，产出候选 PNG 输出块。
//!
//! 边界：不写文件、不回写编辑态、没有资源 id/版本/租约；宿主当前只把 outputs
//! 显示在信息面板。显式保存/资源提交属于 C-03/C-04，本模板不冒充已实现。

use std::fs::{File, OpenOptions};
use std::io::{self, stdin, stdout, Read, Write};

use serde_json::{json, Value};

mod png;
mod protocol;

use protocol::{arg_value, read_frame, write_frame};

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
            Self::Local(stream) => stream.read(buf),
            Self::Pipe(stream) => stream.read(buf),
        }
    }
}

impl Write for Stream {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        match self {
            Self::Local(stream) => stream.write(buf),
            Self::Pipe(stream) => stream.write(buf),
        }
    }

    fn flush(&mut self) -> io::Result<()> {
        match self {
            Self::Local(stream) => stream.flush(),
            Self::Pipe(stream) => stream.flush(),
        }
    }
}

fn main() {
    if let Err(e) = run() {
        eprintln!("rupix sdk template generator: {e}");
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
    let response = build_response(&request);
    let bytes = serde_json::to_vec(&response).map_err(|e| format!("response JSON: {e}"))?;
    write_frame(&mut stream, &bytes)
}

fn param_text(request: &Value, key: &str) -> Option<String> {
    if let Some(value) = request.get("params").and_then(|p| p.get(key)) {
        if let Some(text) = value.as_str() {
            return Some(text.to_string());
        }
        if value.is_number() || value.is_boolean() {
            return Some(value.to_string());
        }
    }
    request
        .get("args")
        .and_then(Value::as_array)
        .and_then(|args| {
            args.iter()
                .filter_map(Value::as_str)
                .find_map(|item| item.strip_prefix(&format!("{key}=")).map(str::to_string))
        })
}

fn param_u32(request: &Value, key: &str, default: u32, max: u32) -> Result<u32, String> {
    let Some(raw) = param_text(request, key) else {
        return Ok(default);
    };
    let value = raw
        .parse::<u32>()
        .map_err(|_| format!("参数 `{key}` 必须是整数，不能是 `{raw}`"))?;
    if value == 0 || value > max {
        return Err(format!("参数 `{key}` 必须落在 1..={max}"));
    }
    Ok(value)
}

fn build_response(request: &Value) -> Value {
    if let Some(action) = request.get("action").and_then(Value::as_str) {
        if action != "run" {
            return json!({"protocol":1,"ok":false,"error":format!("不支持的 action：{action}")});
        }
    }
    let width = match param_u32(request, "width", 64, 256) {
        Ok(value) => value,
        Err(e) => return json!({"protocol":1,"ok":false,"error":e}),
    };
    let height = match param_u32(request, "height", 64, 256) {
        Ok(value) => value,
        Err(e) => return json!({"protocol":1,"ok":false,"error":e}),
    };
    let scheme = param_text(request, "scheme").unwrap_or_else(|| "mono".to_string());
    let bytes = match png::encode(width, height, &scheme) {
        Ok(value) => value,
        Err(e) => return json!({"protocol":1,"ok":false,"error":e}),
    };
    let b64 = png::base64(&bytes);
    let note = format!(
        "# 候选图\n\n- 尺寸：{width}×{height}\n- 配色：{scheme}\n- PNG：{} 字节\n\n这是候选输出，不是已保存文件；当前没有资源 id/版本/租约，也没有 image.write 回写。",
        bytes.len()
    );
    if request.get("protocol").and_then(Value::as_u64) == Some(2) {
        json!({
            "protocol": 2,
            "ok": true,
            "outputs": [
                {"type":"image","title":"候选图","format":"png","base64":b64},
                {"type":"text","title":"说明","text":note}
            ]
        })
    } else {
        json!({"protocol":1,"ok":true,"text":format!("{note}\n\n协议 2 支持图片/表格/帧输出块；此模板按 v1 最小形状回包，宿主同时接受 v1 与 v2。")})
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn v2_response_has_a_png_output() {
        let request =
            json!({"protocol":2,"action":"run","params":{"width":4,"height":2,"scheme":"ocean"}});
        let response = build_response(&request);
        assert_eq!(response["ok"], json!(true));
        assert_eq!(response["outputs"][0]["type"], json!("image"));
        assert!(response["outputs"][0]["base64"]
            .as_str()
            .unwrap_or_default()
            .starts_with("iVBOR"));
    }

    #[test]
    fn out_of_range_size_is_rejected() {
        let request = json!({"protocol":2,"action":"run","params":{"width":9999}});
        assert_eq!(build_response(&request)["ok"], json!(false));
    }

    #[test]
    fn args_form_is_supported_for_local_probe() {
        let request = json!({"protocol":1,"args":["width=8","height=8","scheme=sunset"]});
        assert_eq!(param_u32(&request, "width", 64, 256).expect("width"), 8);
        assert_eq!(param_text(&request, "scheme"), Some("sunset".to_string()));
    }

    #[test]
    fn unknown_action_is_refused() {
        let response = build_response(&json!({"protocol":2,"action":"settings"}));
        assert_eq!(response["ok"], json!(false));
    }
}
