# Plan: Hoạt ảnh tương tác cho trình xem trace

**Spec:** `spec.md` · **Research:** `research.md`

## Thiết kế

Không thêm dependency. Chuyển động dùng hai cơ chế:

- **CSS transition, bật theo bước.** Gốc trình xem có `data-motion="on"` khi bước hiện tại được
  phép animate (tiêu chí 1), `off` khi không. Mọi transition (vạch dòng, màu ô vừa đổi, màu nút
  và cạnh cây) chỉ khai báo dưới `[data-motion="on"]`, nên kéo thanh tua là đổi ngay.
- **FLIP bằng Web Animations API** cho thứ đổi chỗ: ghi vị trí ô sau mỗi lần vẽ, lần vẽ sau tính
  độ lệch, chạy `element.animate()` từ vị trí cũ về `none`. Chỉ `transform` và `opacity`.
  Frame mới của call stack cũng đi đường này (`useListMotion`).
- **Cây SVG** (DSU, segment tree) không transition được thuộc tính `transform`/`x1` của SVG bằng
  CSS, nên `useTreeMotion` nội suy vị trí nút và đầu cạnh bằng `requestAnimationFrame` với cùng
  đường cong `--ease-out`; nút và cạnh mới hiện dần.

Quyết định animate nằm ở một hook duy nhất `useStepMotion()`: bước lệch đúng 1 so với lần vẽ trước,
và (`playing`, hoặc `single` mà cách lần đi trước ≥ 90 ms), và không reduced motion. Thời lượng
420 ms (`--dur-long`) khi đi từng bước, min(420, 60% nhịp) khi tự chạy. Bản đầu dùng 220 ms với
đường cong ease-out mạnh: xem từng khung hình thì quãng di chuyển xong trong ~60 ms đầu, mắt thấy
như nháy, nên nâng lên 420 ms.

Kế hoạch chuyển động của một dãy là hàm thuần `planSeq(prev, cur, kind)` → đổi chỗ, chép từ ô
nguồn duy nhất, dịch hàng đợi (lấy ra đầu k phần tử, thêm cuối), phần tử mới; test được bằng Vitest.
Dòng "Bước này" là hàm thuần `describeStep(prev, cur)` trên hai bước của trace.

## Cấu trúc thư mục (luật 3 của `CLAUDE.md`)

```
web/src/features/motion/
  useStepMotion.ts     # quyết định animate + thời lượng, theo dõi reduced motion
  flip.ts              # đo vị trí, chạy FLIP, hiện dần giá trị mới, giải cubic-bezier
  hooks.ts             # useSeqMotion (ô + con trỏ), useRiseOnChange (bảng), useListMotion (frame)
  useTreeMotion.ts     # nút và cạnh cây SVG trượt theo rAF
  ExecBar.tsx          # vạch dòng hiện tại + mũi tên đỏ, trượt bằng transform
  planSeq.ts           # kế hoạch chuyển động của mảng/vector/queue/deque/stack
  describeStep.ts      # dữ liệu cho dòng "Bước này"
  StepNarration.tsx    # dòng "Bước này"
  JudgeStatus.tsx      # màn hình chờ dạng giai đoạn (kiểu online judge)
  motion.css           # transition/keyframes, tất cả dưới [data-motion="on"] và reduced motion
  __tests__/           # planSeq, stepMotion, describeStep
```

Nối vào chỗ có sẵn bằng vài dòng: `Viewer.tsx` (data-motion, tab), `Controls.tsx` (dòng Bước này),
`CodeView.tsx` (vạch dòng), `ValueView.tsx` (ô, con trỏ), `VarsPanel.tsx` (frame mới),
`Semantic.tsx` (nút và cạnh cây dùng `transform` để trượt được), `EditorPage.tsx` (màn hình chờ).

## Quét Hallmark (trang có sẵn, không phải bản dựng mới)

Theo `flow.md` § "The sweep, for a page Hallmark did not build": genre modern-minimal (suy ra),
scope app; sửa phần vật liệu tại chỗ (token màu, chuỗi meta có dấu chấm giữa, thẻ lồng thẻ,
`overflow-x: clip`, khung có trần 1600 px), dấu kiểm ở dòng đầu `styles.css`.
