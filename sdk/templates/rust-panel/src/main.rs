//! 常驻面板作者的参考骨架：声明订阅 + 初始视图模型。
//!
//! ★ 诚实边界：宿主 D-03/D-04 目前只有纯契约与投影，没有真实面板窗口、会话租约、
//! 事件线格式。这个 exe 可编译、可走 once 的 outputs 帧，但**不是已可常驻的宿主面板**。

use std::fs::File;
use std::io::{self, Read, Write};

use serde_json::{json, Value};

mod protocol;

use protocol::{arg_value, read_frame, write_frame};

struct LocalStdio;

impl Read for LocalStdio {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> {
        io::stdin().read(buf)
    }
}

impl Write for LocalStdio {
    fn write(&mut self, buf: &[u8]) -> io::Result<usize> {
        io::stdout().write(buf)
    }

    fn flush(&mut self) -> io::Result<()> {
        io::stdout().flush()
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

fn declaration() -> Value {
    json!({
        "id": "sdk-template-panel.summary",
        "version": 1,
        "subscriptions": {"current_image": true, "selection": false, "close": true},
        "content_types": ["text", "table"]
    })
}

fn initial_outputs() -> Vec<Value> {
    vec![
        json!({"type":"text","title":"面板说明","text":"这是面板视图模型示例；宿主当前不常驻此插件。"}),
        json!({"type":"table","title":"声明","rows":[
            ["current_image", "subscribe"],
            ["selection", "none"],
            ["close", "subscribe"]
        ]}),
    ]
}

fn main() {
    if let Err(e) = run() {
        eprintln!("rupix sdk template panel: {e}");
        std::process::exit(2);
    }
}

fn run() -> Result<(), String> {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|arg| arg == "--emit-declaration") {
        println!("{}", declaration());
        return Ok(());
    }
    let protocol = arg_value(&args, "--rupix-protocol").unwrap_or("2");
    if protocol != "2" {
        return Err("面板骨架示例只按协议 v2 输出视图模型".into());
    }
    let local_stdio = args.iter().any(|arg| arg == "--rupix-local-stdio");
    let mut stream = if local_stdio {
        Stream::Local(LocalStdio)
    } else {
        let pipe = arg_value(&args, "--rupix-pipe").ok_or("missing --rupix-pipe")?;
        Stream::Pipe(
            std::fs::OpenOptions::new()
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

fn build_response(request: &Value) -> Value {
    if let Some(action) = request.get("action").and_then(Value::as_str) {
        if action != "run" {
            return json!({"protocol":2,"ok":false,"error":format!("不支持的 action：{action}")});
        }
    }
    json!({"protocol":2,"ok":true,"outputs":initial_outputs()})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn declaration_matches_the_projection_shape() {
        let d = declaration();
        assert_eq!(d["subscriptions"]["current_image"], json!(true));
        assert_eq!(d["subscriptions"]["selection"], json!(false));
        assert_eq!(d["subscriptions"]["close"], json!(true));
        assert_eq!(d["content_types"], json!(["text", "table"]));
    }

    #[test]
    fn initial_outputs_are_text_and_table() {
        let outputs = initial_outputs();
        assert_eq!(outputs.len(), 2);
        assert_eq!(outputs[0]["type"], json!("text"));
        assert_eq!(outputs[1]["type"], json!("table"));
    }

    #[test]
    fn unknown_action_is_refused() {
        let r = build_response(&json!({"protocol":2,"action":"settings"}));
        assert_eq!(r["ok"], json!(false));
    }
}
