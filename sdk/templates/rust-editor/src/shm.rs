//! RPXIMG01 共享内存：只读输入 + 新建输出映射（协议 v1 §5/§7）。

use windows::core::PCWSTR;
use windows::Win32::Foundation::{CloseHandle, GetLastError, HANDLE, INVALID_HANDLE_VALUE};
use windows::Win32::System::Memory::{
    CreateFileMappingW, MapViewOfFile, OpenFileMappingW, UnmapViewOfFile, FILE_MAP_READ,
    FILE_MAP_WRITE, MEMORY_MAPPED_VIEW_ADDRESS, PAGE_READWRITE,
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

pub struct OutputMapping {
    handle: HANDLE,
    view: MEMORY_MAPPED_VIEW_ADDRESS,
}

impl Drop for OutputMapping {
    fn drop(&mut self) {
        unsafe {
            let _ = UnmapViewOfFile(self.view);
            let _ = CloseHandle(self.handle);
        }
    }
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

fn header_bytes(width: u32, height: u32, stride: u32, len: u32) -> [u8; HEADER_BYTES] {
    let mut head = [0u8; HEADER_BYTES];
    head[0..8].copy_from_slice(MAGIC);
    head[8..12].copy_from_slice(&width.to_le_bytes());
    head[12..16].copy_from_slice(&height.to_le_bytes());
    head[16..20].copy_from_slice(&stride.to_le_bytes());
    head[20..24].copy_from_slice(&len.to_le_bytes());
    head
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
    let head = map(mapping, HEADER_BYTES, FILE_MAP_READ)
        .map_err(|e| format!("映射共享内存 {name} 的头部失败：{e}"))?;
    let header = {
        let bytes = std::slice::from_raw_parts(head.Value as *const u8, HEADER_BYTES);
        parse_header(bytes)
    };
    let _ = UnmapViewOfFile(head);
    let header = header?;

    let total = HEADER_BYTES + header.len as usize;
    let view = map(mapping, total, FILE_MAP_READ)
        .map_err(|e| format!("映射共享内存 {name} 的像素失败：{e}"))?;
    let out = {
        let bytes = std::slice::from_raw_parts(view.Value as *const u8, total);
        flatten(bytes, &header)
    };
    let _ = UnmapViewOfFile(view);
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

unsafe fn map(
    mapping: &HANDLE,
    bytes: usize,
    rights: windows::Win32::System::Memory::FILE_MAP,
) -> Result<MEMORY_MAPPED_VIEW_ADDRESS, String> {
    let view = MapViewOfFile(*mapping, rights, 0, 0, bytes);
    if view.Value.is_null() {
        return Err(format!("Win32 错误 {}", GetLastError().0));
    }
    Ok(view)
}

/// 新建可写映射供宿主拷回；返回的名字必须放进响应的 `image.name`。
pub fn create_rgba(
    name: &str,
    width: u32,
    height: u32,
    rgba: &[u8],
) -> Result<OutputMapping, String> {
    let stride = width.checked_mul(4).ok_or("宽度溢出")?;
    let len = u64::from(stride) * u64::from(height);
    if len > MAX_PIXEL_BYTES || rgba.len() != len as usize {
        return Err("回传像素长度与尺寸不符".into());
    }
    let wide: Vec<u16> = name.encode_utf16().chain(std::iter::once(0)).collect();
    unsafe {
        let handle = CreateFileMappingW(
            INVALID_HANDLE_VALUE,
            None,
            PAGE_READWRITE,
            0,
            (HEADER_BYTES as u32).wrapping_add(len as u32),
            PCWSTR(wide.as_ptr()),
        )
        .map_err(|e| format!("创建输出共享内存失败：{e}"))?;
        let view = match map(&handle, HEADER_BYTES + len as usize, FILE_MAP_WRITE) {
            Ok(view) => view,
            Err(e) => {
                let _ = CloseHandle(handle);
                return Err(e);
            }
        };
        let head = header_bytes(width, height, stride, len as u32);
        std::ptr::copy_nonoverlapping(head.as_ptr(), view.Value as *mut u8, HEADER_BYTES);
        std::ptr::copy_nonoverlapping(
            rgba.as_ptr(),
            (view.Value as *mut u8).add(HEADER_BYTES),
            rgba.len(),
        );
        Ok(OutputMapping { handle, view })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn header_round_trips_and_rejects_lies() {
        let head = header_bytes(2, 2, 8, 16);
        assert_eq!(parse_header(&head).expect("header").len, 16);
        assert!(parse_header(&[0u8; HEADER_BYTES]).is_err());
        assert!(parse_header(&header_bytes(2, 2, 7, 14)).is_err());
        assert!(parse_header(&header_bytes(2, 2, 8, 15)).is_err());
        assert!(
            parse_header(&header_bytes(4, 4, 0x4000_0001, 4)).is_err(),
            "stride*height 溢出 u32 后恰好等于 len 也必须拒绝"
        );
    }

    #[test]
    fn flatten_rejects_a_short_mapping() {
        let header = ImageHeader {
            width: 2,
            height: 2,
            stride: 8,
            len: 16,
        };
        assert!(flatten(&[0u8; HEADER_BYTES + 8], &header).is_err());
    }
}
