//! RuPix 命令型参考插件：图进、RGBA 统计出。
//!
//! 只用宿主给的共享内存像素；不解文件、不联网、不写盘、不旋转朝向。
//! 线格式见 protocol/protocol-v1.md；v2 的 outputs 见 protocol/protocol-v2.md。

use std::fs::{File, OpenOptions};
use std::io::{self, stdin, stdout, Read, Write};

use serde_json::{json, Value};

mod protocol;
mod shm;

use protocol::{arg_value, read_frame, write_frame};
use shm::read_mapping;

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
        eprintln!("rupix sdk template command: {e}");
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
        let file = OpenOptions::new()
            .read(true)
            .write(true)
            .open(pipe)
            .map_err(|e| format!("open pipe failed: {e}"))?;
        Stream::Pipe(file)
    };
    let request_json = read_frame(&mut stream)?;
    let request: Value =
        serde_json::from_slice(&request_json).map_err(|e| format!("request JSON: {e}"))?;
    let response = build_response(&request);
    let bytes = serde_json::to_vec(&response).map_err(|e| format!("response JSON: {e}"))?;
    write_frame(&mut stream, &bytes)
}

fn build_response(request: &Value) -> Value {
    if let Some(action) = request.get("action").and_then(Value::as_str) {
        if action != "run" {
            return json!({"protocol":1,"ok":false,"error":format!("不支持的 action：{action}")});
        }
    }
    let Some(name) = request
        .get("image")
        .and_then(|image| image.get("name"))
        .and_then(Value::as_str)
    else {
        return json!({"protocol":1,"ok":false,"error":
            "请求里没有整图像素（image 字段缺席）。宿主只在声明 image.read 且当前图未超过像素闸时下发；请换更小的图，不要报『未检出』。"});
    };
    let raster = match read_mapping(name) {
        Ok(value) => value,
        Err(e) => return json!({"protocol":1,"ok":false,"error":e}),
    };

    let total = raster.width * raster.height;
    let step = (total / 200_000).max(1);
    let mut sums = [0u64; 4];
    let mut count = 0u64;
    for i in (0..total).step_by(step) {
        let offset = i * 4;
        for (c, &v) in raster.rgba[offset..offset + 4].iter().enumerate() {
            sums[c] += v as u64;
        }
        count += 1;
    }
    let means = sums.map(|v| v / count);
    let coverage = match (
        request.get("source"),
        request.get("sample_step").and_then(Value::as_u64),
    ) {
        (Some(source), step) => {
            let source_pixels = source
                .get("width")
                .and_then(Value::as_u64)
                .zip(source.get("height").and_then(Value::as_u64))
                .map(|(w, h)| w * h)
                .unwrap_or(0);
            if source_pixels == 0 {
                "全量".to_string()
            } else {
                format!(
                    "{}%（步长 {}，原图 {} 像素）",
                    (total as u64) * 100 / source_pixels.max(1),
                    step.unwrap_or(1),
                    source_pixels
                )
            }
        }
        _ => "全量".to_string(),
    };

    let text = format!(
        "# RGBA 摘要\n\n- 送入尺寸：{}×{}\n- 均值：R={} G={} B={} A={}\n- 覆盖：{}\n\n像素是宿主按屏上朝向给的；本插件不再旋转。",
        raster.width, raster.height, means[0], means[1], means[2], means[3], coverage
    );
    let rows = vec![
        json!(["宽度", raster.width.to_string()]),
        json!(["高度", raster.height.to_string()]),
        json!(["R", means[0].to_string()]),
        json!(["G", means[1].to_string()]),
        json!(["B", means[2].to_string()]),
        json!(["A", means[3].to_string()]),
        json!(["覆盖", coverage]),
    ];
    if request.get("protocol").and_then(Value::as_u64) == Some(2) {
        json!({
            "protocol": 2,
            "ok": true,
            "text": text,
            "outputs": [
                {"type":"text","title":"摘要","text":text},
                {"type":"table","title":"统计","rows":rows}
            ]
        })
    } else {
        json!({"protocol":1,"ok":true,"text":text})
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn missing_pixels_are_an_explained_failure() {
        let r = build_response(&json!({"protocol":1,"image_path":"placeholder.png"}));
        assert_eq!(r["ok"], json!(false));
        assert!(r["error"]
            .as_str()
            .unwrap_or_default()
            .contains("image 字段缺席"));
    }

    #[test]
    fn unknown_action_is_refused() {
        let r = build_response(&json!({"protocol":1,"action":"settings"}));
        assert_eq!(r["ok"], json!(false));
        assert!(r["error"]
            .as_str()
            .unwrap_or_default()
            .contains("不支持的 action"));
    }
}
