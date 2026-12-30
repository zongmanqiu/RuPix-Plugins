//! 像素分布统计：共享内存里的 RGBA8 整图 → R / G / B / 亮度四组 256 箱。
//!
//! 纪律三条（与 `checkup` 同族）：
//! 1. **如实交代来路**。宿主下发的像素不一定是原图全量：超过 8 MP 时它会**等距抽样**
//!    （每 N 像素取 1 点，只挑不混），首帧也可能只是视口档。报告里必须写清"这份像素
//!    对应原图多少"——0.1.6 之前一律写"全量，未抽稀"，在 561×561 的预览档上就是假话。
//! 2. **全透明像素不算数**。屏幕上那些位置画的是棋盘格，不是图像颜色，
//!    把它们算进亮度会把任何带透明边的图拉出一大坨假的"死黑"。
//! 3. **公式写死**：亮度用 Rec.601 的整数近似 `(77R + 150G + 29B) >> 8`
//!    （与 `checkup` 的清晰度段同一份灰度定义，两张报告可以横着比）。

use crate::shm::Raster;

/// 这份像素的来路：原图多大、抽没抽样。
///
/// 宿主在请求里给 `source = {width, height}` 与 `sample_step`；两者都不给（老宿主、
/// 或本来就是全量）= [`Input::FULL`]，报文与 0.1.6 逐字相同。
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Input {
    pub source: Option<(u32, u32)>,
    pub step: u32,
}

impl Input {
    /// 全量、未抽样（也是"宿主没说"时的默认：宁可说全量，也不替宿主猜）。
    pub const FULL: Input = Input {
        source: None,
        step: 1,
    };

    /// 这份像素覆盖原图的比例（百分比）；宿主没给原图尺寸时返回 `None`。
    ///
    /// 只给数，不再生成"全量 / 抽样 / 预览档"那几句说明；口径仍按三态事实：
    /// `step > 1` 即抽样，`step == 1` 且像素比原图小即预览档——都体现在
    /// `尺寸 / 原图 / 抽样步长 / 覆盖率` 四行里。
    pub fn coverage_pct(&self, w: usize, h: usize) -> Option<f64> {
        let (sw, sh) = self.source?;
        let total = sw as u64 * sh as u64;
        if total == 0 {
            return None;
        }
        Some((w as u64 * h as u64) as f64 * 100.0 / total as f64)
    }
}

pub const BINS: usize = 256;
pub const CH_R: usize = 0;
pub const CH_G: usize = 1;
pub const CH_B: usize = 2;
pub const CH_L: usize = 3;

/// 亮度公式。单独留一个函数是为了让它能被单测直接钉住，而不是藏在循环里。
pub fn luma(r: u8, g: u8, b: u8) -> u8 {
    ((77u32 * r as u32 + 150u32 * g as u32 + 29u32 * b as u32) >> 8) as u8
}

/// 千分位数字（报告里 2300 万像素写成 `23,043,840`，读得快）。
fn num(n: u64) -> String {
    let s = n.to_string();
    let mut out = String::with_capacity(s.len() + s.len() / 3);
    for (i, c) in s.chars().enumerate() {
        if i > 0 && (s.len() - i).is_multiple_of(3) {
            out.push(',');
        }
        out.push(c);
    }
    out
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Histogram {
    /// 四组 × 256 箱；`[3]` 是亮度。
    pub bins: [[u32; BINS]; 4],
    /// 原图尺寸（报告里要印"统计范围"，不许拿 0 占位糊过去）。
    pub width: usize,
    pub height: usize,
    /// 真正参与统计的像素数（alpha > 0）。
    pub counted: u64,
    /// 因 alpha == 0 跳过的像素数。
    pub transparent: u64,
    /// 四组各自的和，用来算均值，避免再遍历一遍箱。
    pub sum: [u64; 4],
}

impl Histogram {
    pub fn accumulate(raster: &Raster) -> Self {
        let mut out = Histogram {
            bins: [[0u32; BINS]; 4],
            width: raster.width,
            height: raster.height,
            counted: 0,
            transparent: 0,
            sum: [0; 4],
        };
        for y in 0..raster.height {
            for x in 0..raster.width {
                let [r, g, b, a] = raster.pixel(x, y);
                if a == 0 {
                    out.transparent += 1;
                    continue;
                }
                let l = luma(r, g, b);
                let vals = [r, g, b, l];
                for (ch, &v) in vals.iter().enumerate() {
                    out.bins[ch][v as usize] += 1;
                    out.sum[ch] += v as u64;
                }
                out.counted += 1;
            }
        }
        out
    }

    pub fn mean(&self, ch: usize) -> f64 {
        if self.counted == 0 {
            return 0.0;
        }
        self.sum[ch] as f64 / self.counted as f64
    }

    /// 中位数所在的箱：累计首次达到半数。空图返回 0。
    pub fn median_bin(&self, ch: usize) -> usize {
        if self.counted == 0 {
            return 0;
        }
        let half = self.counted.div_ceil(2);
        let mut acc = 0u64;
        for (i, n) in self.bins[ch].iter().enumerate() {
            acc += *n as u64;
            if acc >= half {
                return i;
            }
        }
        BINS - 1
    }

    /// 峰值箱。**平票取箱号小的那个**——判词不许依赖遍历方向或哈希次序。
    pub fn peak_bin(&self, ch: usize) -> usize {
        let mut best = 0usize;
        for i in 1..BINS {
            if self.bins[ch][i] > self.bins[ch][best] {
                best = i;
            }
        }
        best
    }

    /// 四条曲线共用同一纵轴时的满格值。
    pub fn global_peak(&self) -> u32 {
        self.bins
            .iter()
            .flat_map(|row| row.iter())
            .copied()
            .max()
            .unwrap_or(0)
    }

    /// 亮度落在 `[lo, hi]` 的像素数（含两端）——暗部与高光溢出都走这里。
    pub fn luma_range(&self, lo: usize, hi: usize) -> u64 {
        self.bins[CH_L][lo..=hi].iter().map(|n| *n as u64).sum()
    }

    pub fn total_pixels(&self) -> u64 {
        self.counted + self.transparent
    }

    /// 数值统计行：面板表格与 v1 文本共用。
    ///
    /// 2026-11-14 用户口径：「很多都是注释性的……直接给各种数字属性就行了」。
    /// 所以这里**只有行头 + 数值**：不写读法、图形说明、纵轴解释，也不描述图表。
    pub fn report_rows(&self, input: Input) -> Vec<(&'static str, String)> {
        let pct = |n: u64| -> f64 {
            if self.counted == 0 {
                0.0
            } else {
                n as f64 * 100.0 / self.counted as f64
            }
        };
        let dark = self.luma_range(0, 5);
        let bright = self.luma_range(250, 255);
        let peak = self.peak_bin(CH_L);
        let means = [self.mean(CH_R), self.mean(CH_G), self.mean(CH_B)];
        let hi = means.iter().copied().fold(f64::MIN, f64::max);
        let lo = means.iter().copied().fold(f64::MAX, f64::min);

        let mut rows: Vec<(&'static str, String)> = Vec::with_capacity(18);
        rows.push(("尺寸", format!("{}×{}", self.width, self.height)));
        if let Some((sw, sh)) = input.source {
            if (sw as usize, sh as usize) != (self.width, self.height) {
                rows.push(("原图", format!("{sw}×{sh}")));
            }
        }
        rows.push(("总像素", num(self.total_pixels())));
        rows.push(("统计点", num(self.counted)));
        rows.push(("透明跳过", num(self.transparent)));
        rows.push(("抽样步长", input.step.max(1).to_string()));
        if let Some(cover) = input.coverage_pct(self.width, self.height) {
            rows.push(("覆盖率", format!("{cover:.2}%")));
        }
        rows.push(("亮度均值", format!("{:.1}", self.mean(CH_L))));
        rows.push(("亮度中位", self.median_bin(CH_L).to_string()));
        rows.push(("亮度峰值", peak.to_string()));
        rows.push((
            "峰值占比",
            format!("{:.2}%", pct(self.bins[CH_L][peak] as u64)),
        ));
        rows.push(("暗部溢出", format!("{}（{:.2}%）", num(dark), pct(dark))));
        rows.push((
            "高光溢出",
            format!("{}（{:.2}%）", num(bright), pct(bright)),
        ));
        rows.push(("R 均值", format!("{:.1}", means[0])));
        rows.push(("G 均值", format!("{:.1}", means[1])));
        rows.push(("B 均值", format!("{:.1}", means[2])));
        rows.push(("通道差", format!("{:.1}", hi - lo)));
        rows
    }

    /// 纯文本报告（v1）：行头补全角空格到同宽，内容跟在后面。
    pub fn report_with(&self, input: Input) -> String {
        let rows = self.report_rows(input);
        let max_label = rows
            .iter()
            .map(|(k, _)| k.chars().count())
            .max()
            .unwrap_or(0);
        let mut out = String::new();
        for (label, value) in rows {
            out.push_str(label);
            for _ in label.chars().count()..=max_label {
                out.push('　');
            }
            out.push_str(&value);
            out.push('\n');
        }
        out.trim_end().to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn raster(px: &[[u8; 4]], w: usize, h: usize) -> Raster {
        Raster {
            width: w,
            height: h,
            rgba: px.iter().flatten().copied().collect(),
        }
    }

    #[test]
    fn luma_formula_matches_rec601_endpoints() {
        assert_eq!(luma(0, 0, 0), 0);
        assert_eq!(luma(255, 255, 255), 255);
        assert_eq!(luma(255, 0, 0), 76, "纯红的 Rec.601 灰度 = 76");
    }

    #[test]
    fn pure_red_lands_where_it_should() {
        let r = raster(&[[255, 0, 0, 255]; 2], 2, 1);
        let h = Histogram::accumulate(&r);
        assert_eq!(h.counted, 2);
        assert_eq!(h.bins[CH_R][255], 2);
        assert_eq!(h.bins[CH_G][0], 2);
        assert_eq!(h.bins[CH_B][0], 2);
        assert_eq!(h.bins[CH_L][76], 2, "亮度箱由公式算，不是复制 R 通道");
        assert_eq!(h.global_peak(), 2);
        assert_eq!(h.peak_bin(CH_R), 255);
    }

    #[test]
    fn fully_transparent_pixels_are_excluded_not_counted_as_black() {
        let r = raster(&[[10, 10, 10, 0], [200, 200, 200, 255]], 2, 1);
        let h = Histogram::accumulate(&r);
        assert_eq!(h.counted, 1);
        assert_eq!(h.transparent, 1);
        assert_eq!(h.bins[CH_L][10], 0, "透明像素不许假装是暗部");
        assert_eq!(h.bins[CH_L][200], 1);
    }

    #[test]
    fn peak_ties_go_to_the_lowest_bin_and_median_is_a_real_bin() {
        let r = raster(&[[10, 20, 30, 255], [200, 210, 220, 255]], 2, 1);
        let h = Histogram::accumulate(&r);
        assert_eq!(h.peak_bin(CH_R), 10, "平票不许依赖遍历方向");
        assert_eq!(h.median_bin(CH_R), 10, "两点的中位数落在较暗那箱");
        assert_eq!(h.luma_range(0, 5), 0);
        // 第二个像素 (200,210,220) 的亮度是 208，不是 B 通道的 220——
        // 这条钉的是"亮度箱由公式算"，不是把某个通道复制一遍。
        assert_eq!(h.bins[CH_L][208], 1);
        assert_eq!(h.bins[CH_B][220], 1);
        assert_eq!(h.luma_range(200, 255), 1);
    }

    #[test]
    fn clipping_counts_use_the_luma_bins() {
        let r = raster(&[[0, 0, 0, 255], [255, 255, 255, 255]], 2, 1);
        let h = Histogram::accumulate(&r);
        assert_eq!(h.luma_range(0, 5), 1);
        assert_eq!(h.luma_range(250, 255), 1);
        assert_eq!(h.mean(CH_L), 127.5);
    }

    #[test]
    fn report_rows_are_numeric_only() {
        let r = raster(&[[255, 0, 0, 255]; 4], 2, 2);
        let h = Histogram::accumulate(&r);
        let rows = h.report_rows(Input::FULL);
        let labels: Vec<&str> = rows.iter().map(|(k, _)| *k).collect();
        for banned in ["读法", "图形", "纵轴", "三通道均值", "统计范围"] {
            assert!(
                !labels.contains(&banned),
                "报告里不许再有说明性行：{banned}"
            );
        }
        let value = |name: &str| {
            rows.iter()
                .find(|(k, _)| *k == name)
                .map(|(_, v)| v.as_str())
                .unwrap_or_else(|| panic!("缺 {name} 行"))
        };
        assert_eq!(value("尺寸"), "2×2");
        assert_eq!(value("统计点"), "4");
        assert_eq!(value("亮度均值"), "76.0");
        assert_eq!(value("暗部溢出"), "0（0.00%）");
    }

    /// 来路只落成数字：原图尺寸、抽样步长、覆盖率；不再写"全量 / 抽样 / 预览档"的句子。
    #[test]
    fn coverage_is_reported_as_numbers() {
        let r = raster(&[[10, 20, 30, 255]; 4], 2, 2);
        let h = Histogram::accumulate(&r);

        assert_eq!(
            h.report_rows(Input::FULL)
                .iter()
                .find(|(k, _)| *k == "覆盖率"),
            None
        );
        assert_eq!(
            Input {
                source: Some((2, 2)),
                step: 1,
            }
            .coverage_pct(2, 2),
            Some(100.0)
        );
        assert_eq!(
            Input {
                source: Some((4, 4)),
                step: 2,
            }
            .coverage_pct(2, 2),
            Some(25.0)
        );

        let sampled = h.report_rows(Input {
            source: Some((4, 4)),
            step: 2,
        });
        let value = |name: &str| {
            sampled
                .iter()
                .find(|(k, _)| *k == name)
                .map(|(_, v)| v.as_str())
                .unwrap_or_else(|| panic!("缺 {name} 行"))
        };
        assert_eq!(value("原图"), "4×4");
        assert_eq!(value("抽样步长"), "2");
        assert_eq!(value("覆盖率"), "25.00%");
        // v1 文本仍可用，且同样只有行头 + 数值。
        let text = h.report_with(Input::FULL);
        assert!(text.contains("亮度均值"), "{text}");
        assert!(!text.contains("读法"), "{text}");
    }
}
