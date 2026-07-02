# EPIC 0: PREDICTABILITY & BASELINE VALIDATION REPORT

> **Ngày thực hiện:** 2026-07-02
> **Dataset:** 3618 draws MB

## 1. Kiểm định Thống kê (Predictability)

### Chi-squared Uniformity Test (00-99)
- **Chi-square Statistic:** 102.12
- **P-value:** 3.9480e-01
- **Kết luận:** KHÔNG CÓ TÍN HIỆU (Fail to reject H0 - Phân bố đều / Random)

### Ljung-Box Autocorrelation Test
| Lag | Ljung-Box Stat | P-value | Kết luận |
|---|---|---|---|
| 1 | 0.41 | 5.2212e-01 | Random |
| 2 | 0.48 | 7.8550e-01 | Random |
| 3 | 3.25 | 3.5534e-01 | Random |
| 7 | 6.04 | 5.3519e-01 | Random |

## 2. Baseline Scorecard (V4.x)
- **Win Rate:** 10.92% (Total: 119)
- **Sharpe Ratio:** -9.28
- **Max Drawdown:** 2520.00 VND
- **Brier Score:** 0.1319

## 3. Metaphysical Baseline (Huyền học)
- **Win Rate:** 85.40% (Total: 18015)
- **Brier Score:** 0.8540

## KẾT LUẬN CUỐI CÙNG
- **Dữ liệu có Signal không?**: KHÔNG
- **Khuyến nghị cho Epic 1-11**: Tạm dừng Epic 3, 4, 7 (Phần Regime-Switching) vì dữ liệu đang random.
