//! RPXIMG01 共享内存只读映射（协议 v1 §5）；模板自带一份，复制后可直接改业务。

use windows::core::PCWSTR;
use windows::Win32::Foundation::{CloseHandle, GetLastError, HANDLE};
use windows::Win32::System::Memory::{
    MapViewOfFile, OpenFileMappingW, UnmapViewOfFile, FILE_MAP_READ, MEMORY_MAPPED_VIEW_ADDRESS,
};

pub const HEADER_BYTES: usize = 32;
pub const MAGIC: &[u8; 8] = b"RPXIMG01";
pub const MAX_PIXEL_BYTES: u64 = 1 << 30;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct ImageHeader {
    pub width: u32,
    pub height: u32,
    pub stride: u32,
    pub len: u32,
}

pub struct Raster {
    pub width: usize,
    pub height: usize,
    pub rgba: Vec<u8>,
}

pub fn parse_header(bytes: &[u8]) -> Result<ImageHeader, String> {
    if bytes.len() < HEADER_BYTES {
        return Err("共享内存头不足 32 字节".into());
    }
    if bytes[0..8] != *MAGIC {
        return Err("共享内存 magic 不是 RPXIMG01".into());
    }
    let num = |o: usize| -> u32 {
        let mut b = [0u8; 4];
        b.copy_from_slice(&bytes[o..o + 4]);
        u32::from_le_bytes(b)
    };
    let header = ImageHeader {
        width: num(8),
        height: num(12),
        stride: num(16),
        len: num(20),
    };
    if header.width == 0 || header.height == 0 {
        return Err("共享内存尺寸是 0".into());
    }
    if (header.stride as u64) < header.width as u64 * 4 {
        return Err("共享内存 stride 小于 width*4".into());
    }
    if (header.len as u64) != (header.stride as u64) * (header.height as u64) {
        return Err("共享内存 len 不等于 stride*height".into());
    }
    if (header.len as u64) > MAX_PIXEL_BYTES {
        return Err("共享内存像素长度过大".into());
    }
    Ok(header)
}

pub fn read_mapping(name: &str) -> Result<Raster, String> {
    let wide: Vec<u16> = name.encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        let mapping = OpenFileMappingW(FILE_MAP_READ.0, false, PCWSTR(wide.as_ptr()))
            .map_err(|e| format!("打开共享内存失败：{e}"))?;
        let out = copy_out(&mapping, name);
        let _ = CloseHandle(mapping);
        out
    }
}

unsafe fn copy_out(mapping: &HANDLE, name: &str) -> Result<Raster, String> {
    let head =
        map(mapping, HEADER_BYTES).map_err(|e| format!("映射共享内存 {name} 的头部失败：{e}"))?;
    let header = {
        let bytes = std::slice::from_raw_parts(head.Value as *const u8, HEADER_BYTES);
        parse_header(bytes)
    };
    let _ = UnmapViewOfFile(head);
    let header = header?;

    let total = HEADER_BYTES + header.len as usize;
    let full = map(mapping, total).map_err(|e| format!("映射共享内存 {name} 的像素失败：{e}"))?;
    let out = {
        let bytes = std::slice::from_raw_parts(full.Value as *const u8, total);
        flatten(bytes, &header)
    };
    let _ = UnmapViewOfFile(full);
    out
}

fn flatten(bytes: &[u8], header: &ImageHeader) -> Result<Raster, String> {
    let width = header.width as usize;
    let height = header.height as usize;
    let stride = header.stride as usize;
    let row = width * 4;
    let mut rgba = vec![0u8; row * height];
    for y in 0..height {
        let src = HEADER_BYTES + y * stride;
        let Some(slice) = bytes.get(src..src + row) else {
            return Err(format!("共享内存像素在第 {y} 行越界"));
        };
        rgba[y * row..(y + 1) * row].copy_from_slice(slice);
    }
    Ok(Raster {
        width,
        height,
        rgba,
    })
}

unsafe fn map(mapping: &HANDLE, bytes: usize) -> Result<MEMORY_MAPPED_VIEW_ADDRESS, String> {
    let view = MapViewOfFile(*mapping, FILE_MAP_READ, 0, 0, bytes);
    if view.Value.is_null() {
        return Err(format!("Win32 错误 {}", GetLastError().0));
    }
    Ok(view)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn header_bytes(width: u32, height: u32, stride: u32, len: u32) -> [u8; HEADER_BYTES] {
        let mut b = [0u8; HEADER_BYTES];
        b[0..8].copy_from_slice(MAGIC);
        b[8..12].copy_from_slice(&width.to_le_bytes());
        b[12..16].copy_from_slice(&height.to_le_bytes());
        b[16..20].copy_from_slice(&stride.to_le_bytes());
        b[20..24].copy_from_slice(&len.to_le_bytes());
        b
    }

    #[test]
    fn parses_padding_and_rejects_lies() {
        assert_eq!(
            parse_header(&header_bytes(2, 2, 10, 20))
                .expect("header")
                .stride,
            10
        );
        assert!(parse_header(&[0u8; HEADER_BYTES]).is_err());
        assert!(parse_header(&header_bytes(0, 2, 8, 16)).is_err());
        assert!(parse_header(&header_bytes(2, 2, 7, 14)).is_err());
        assert!(parse_header(&header_bytes(2, 2, 8, 15)).is_err());
    }

    #[test]
    fn rejects_len_that_equals_wrapped_stride_times_height() {
        assert!(
            parse_header(&header_bytes(4, 4, 0x4000_0001, 4)).is_err(),
            "stride*height 溢出 u32 后恰好等于 len 也必须拒绝"
        );
    }
}
