//! 纯 std 的 8-bit RGBA PNG 编码器：只写 stored DEFLATE 块，不引图像库。

const MAX_PIXELS: u32 = 256 * 256;

fn crc32(bytes: impl Iterator<Item = u8>) -> u32 {
    let mut crc = 0xFFFF_FFFFu32;
    for byte in bytes {
        crc ^= byte as u32;
        for _ in 0..8 {
            crc = if crc & 1 != 0 {
                (crc >> 1) ^ 0xEDB8_8320
            } else {
                crc >> 1
            };
        }
    }
    !crc
}

fn adler32(data: &[u8]) -> u32 {
    let mut a = 1u32;
    let mut b = 0u32;
    for byte in data {
        a = (a + *byte as u32) % 65521;
        b = (b + a) % 65521;
    }
    (b << 16) | a
}

fn chunk(kind: &[u8; 4], payload: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(12 + payload.len());
    out.extend_from_slice(&(payload.len() as u32).to_be_bytes());
    out.extend_from_slice(kind);
    out.extend_from_slice(payload);
    let crc = crc32(kind.iter().copied().chain(payload.iter().copied()));
    out.extend_from_slice(&crc.to_be_bytes());
    out
}

fn zlib_stored(data: &[u8]) -> Vec<u8> {
    let mut out = vec![0x78, 0x01];
    let mut pos = 0usize;
    while pos < data.len() {
        let size = (data.len() - pos).min(65535);
        let last = pos + size == data.len();
        let len = size as u16;
        out.push(if last { 1 } else { 0 });
        out.extend_from_slice(&len.to_le_bytes());
        out.extend_from_slice(&(!len).to_le_bytes());
        out.extend_from_slice(&data[pos..pos + size]);
        pos += size;
    }
    out.extend_from_slice(&adler32(data).to_be_bytes());
    out
}

fn palette(name: &str) -> [[u8; 4]; 2] {
    match name {
        "ocean" => [[12, 44, 92, 255], [86, 180, 210, 255]],
        "sunset" => [[88, 24, 36, 255], [245, 176, 72, 255]],
        _ => [[18, 18, 22, 255], [232, 232, 236, 255]],
    }
}

pub fn encode(width: u32, height: u32, scheme: &str) -> Result<Vec<u8>, String> {
    if width == 0 || height == 0 || width.saturating_mul(height) > MAX_PIXELS {
        return Err(format!("尺寸必须非空且不超过 {MAX_PIXELS} 像素"));
    }
    let colors = palette(scheme);
    let row_bytes = width as usize * 4;
    let mut raw = Vec::with_capacity(height as usize * (row_bytes + 1));
    for y in 0..height as usize {
        raw.push(0);
        for x in 0..width as usize {
            let color = colors[(x / 8 + y / 8) % 2];
            raw.extend_from_slice(&color);
        }
    }

    let mut ihdr = Vec::with_capacity(13);
    ihdr.extend_from_slice(&width.to_be_bytes());
    ihdr.extend_from_slice(&height.to_be_bytes());
    ihdr.extend_from_slice(&[8, 6, 0, 0, 0]);

    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    out.extend_from_slice(&chunk(b"IHDR", &ihdr));
    out.extend_from_slice(&chunk(b"IDAT", &zlib_stored(&raw)));
    out.extend_from_slice(&chunk(b"IEND", &[]));
    if out.len() > 4 * 1024 * 1024 {
        return Err("生成的 PNG 超过 4 MB 输出上限".into());
    }
    Ok(out)
}

pub fn base64(data: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity(data.len().div_ceil(3) * 4);
    for triplet in data.chunks(3) {
        let a = triplet[0] as u32;
        let b = triplet.get(1).copied().unwrap_or(0) as u32;
        let c = triplet.get(2).copied().unwrap_or(0) as u32;
        let value = (a << 16) | (b << 8) | c;
        out.push(TABLE[((value >> 18) & 63) as usize] as char);
        out.push(TABLE[((value >> 12) & 63) as usize] as char);
        out.push(if triplet.len() > 1 {
            TABLE[((value >> 6) & 63) as usize] as char
        } else {
            '='
        });
        out.push(if triplet.len() > 2 {
            TABLE[(value & 63) as usize] as char
        } else {
            '='
        });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn png_has_signature_ihdr_idat_and_iend() {
        let bytes = encode(2, 2, "mono").expect("encode");
        assert!(bytes.starts_with(b"\x89PNG\r\n\x1a\n"));
        assert!(bytes.windows(4).any(|w| w == b"IHDR"));
        assert!(bytes.windows(4).any(|w| w == b"IDAT"));
        assert!(bytes.ends_with(&chunk(b"IEND", &[])));
    }

    #[test]
    fn invalid_size_is_refused() {
        assert!(encode(0, 4, "mono").is_err());
        assert!(encode(257, 257, "mono").is_err());
    }

    #[test]
    fn base64_uses_standard_padding() {
        assert_eq!(base64(b"f"), "Zg==");
        assert_eq!(base64(b"fo"), "Zm8=");
        assert_eq!(base64(b"foo"), "Zm9v");
    }
}
