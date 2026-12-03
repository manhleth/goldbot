# Kiến thức từ kênh Telegram Lucytraining ("Lucy Free Training"), đọc 2026-12-01

Nguồn: toàn bộ khoảng 75 post còn hiển thị của t.me/Lucytraining (post 1 → 76) và 19 ảnh. 8 video không xem được.
Kênh không ghi ngày đăng; các chart trong ảnh là của năm 2021–2023.

**Đánh giá chung:** kênh chủ yếu dạy quản lý vốn, giờ giao dịch và tâm lý. **Không có quy tắc vẽ trendline định lượng**:
không nói nối râu hay nối thân nến, không có số điểm chạm tối thiểu, không có dung sai. Kênh cũng không công bố số liệu
backtest. Mọi quy tắc dưới đây phải tự backtest lại trước khi dùng.

## 1. Quản lý vốn (post 18, 19, 20)

- Rủi ro mỗi lệnh 1% tài khoản. Thua liên tiếp 3 lệnh trong ngày thì nghỉ hết ngày.
- Lot = tiền rủi ro / khoảng SL. Nếu vào 2 điểm entry thì chia đôi lot.
- Giá chạy được khoảng 1R thì chốt 1/2 vị thế. Phần còn lại dời SL về giá vào (an toàn hơn), hoặc giữ SL cũ chạy tới mục tiêu kế tiếp.
- Có kế hoạch bằng văn bản và nhật ký giao dịch; xem lại mỗi ngày và mỗi tuần. Plan sai trong ngày thì không giao dịch.

## 2. Giờ và khung thời gian (post 24, 27, 29)

- Giờ có sóng (giờ Việt Nam, suy ra từ ngữ cảnh): phiên Á 8–11h, phiên Âu 13–17h, phiên Mỹ 19–22h. Ngoài các giờ này thị trường "chỉ sideway". Không trade sau 22h.
- Lập plan trên H1, H4, D1; tìm điểm vào ở M1, M5, M15 để SL ngắn hơn.
- Thứ tự kiểm tra trước khi vào lệnh: quản lý vốn → giờ giấc → điểm vào theo plan (phải nhìn ra được mô hình).

## 3. Mô hình giá (post 28, ảnh bảng mô hình kinh điển)

| Nhóm | Mô hình | Vào lệnh | SL | Mục tiêu |
|---|---|---|---|---|
| Đảo chiều | Hai đỉnh / hai đáy, vai-đầu-vai (thuận/ngược), nêm tăng / nêm giảm | Phá neckline / cạnh nêm | **Trên đỉnh cao nhất / dưới đáy thấp nhất của mô hình** | Chiều cao mô hình đo từ điểm phá |
| Tiếp diễn | Nêm ngược chiều xu hướng, hình chữ nhật, cờ đuôi nheo (pennant) | Phá cạnh theo chiều xu hướng trước đó | Cạnh đối diện | Chiều cao / cán cờ |
| Hai chiều | Tam giác tăng, tam giác giảm, tam giác cân | Phá cạnh nào thì theo chiều đó (có entry cho cả 2 chiều) | Cạnh đối diện | Chiều cao tam giác |

- Post 41 (chart M30): trendline giảm nối 3 đỉnh (qua râu). Sau khi giá phá lên, **vào lệnh khi giá hồi về retest đường đã phá**, SL dưới đáy sâu nhất.
- Post 57 – **Quasimodo (QML) tiếp diễn**: chuỗi H → HH → L → LL. Mức QML là đỉnh H trước HH. Giá hồi về mức QML tạo LH thì SELL (bản tăng thì ngược lại). Cấu trúc này lặp lại trong xu hướng.
- Post 47: hai đỉnh / hai đáy. Kháng cự và hỗ trợ đầu tiên là các đỉnh, đáy cũ; hai đỉnh càng cách xa nhau thì tác động tâm lý càng mạnh. Không có ngưỡng số liệu.
- Post 54: vào lệnh gần rìa vùng tắc nghẽn (biên vùng đi ngang). Không có số liệu.

## 4. Đối chiếu với bot ONE

| Kiến thức | Bot hiện tại | Có thể thử |
|---|---|---|
| Rủi ro 1%/lệnh, nghỉ sau 3 lệnh thua liên tiếp trong ngày | 5% / 2,5% tài khoản mỗi lệnh, không dừng theo ngày | Giảm rủi ro; thêm điều kiện dừng sau 3 lệnh thua (bot cũ có `risk.max_consecutive_losses`, bot ONE chưa dùng) |
| Chốt 1/2 ở 1R, dời SL về giá vào | Không chốt, gồng theo đỉnh/đáy | `take_partial` đã thử ở bot scalp: kém hơn. Swing chưa thử |
| SL ngoài đỉnh/đáy của mô hình | SL lùi vào trong cạnh vừa phá 1 ATR | Thử SL ở cực trị của mô hình (SL xa hơn, lot nhỏ hơn) |
| Vào khi retest đường đã phá | Vào lệnh thị trường ngay khi nến phá đóng cửa | Thử vào khi retest (`playbook/retest.py`, `tl_scales` retest đã có) |
| Hai đỉnh/đáy, vai-đầu-vai, nêm, chữ nhật, pennant | Có: cờ, kênh, tam giác, neckline (≥ 3 chạm) | Thêm hai đỉnh/đáy, nêm |
| Tam giác hai chiều | Chỉ phá theo xu hướng H4 | Giữ nguyên (lọc xu hướng đang có lợi) |
| Quasimodo | Không có | Thêm loại điểm vào theo cấu trúc HH/LL (cần định nghĩa và backtest) |
| Giờ có sóng 8–11h, 13–17h, 19–22h (giờ VN) | Không lọc giờ (bot swing giữ nhiều ngày) | Thử cho bot scalp |
