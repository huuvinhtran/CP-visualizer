# Bản đồ kiến thức Competitive Programming (CP)

> Tài liệu nền cho tính năng "nhận diện kiến thức được áp dụng trong code" của Competitive Programming Visualizer.
> Tổng hợp ngày 05/12/2026 từ cây chủ đề của cp-algorithms.com, USACO Guide (Bronze → Platinum) và CSES Problem Set (400 bài, 18 nhóm). Cột "Dấu hiệu trong code" và "Cách visualize" do Claude soạn dựa trên kiến thức chuyên môn, dùng làm heuristic khởi điểm cho bộ nhận diện.

## 1. Thang độ khó dùng trong app

| Mức app | USACO Guide | VNOI Wiki | Ý nghĩa |
|---|---|---|---|
| L1 | Bronze | ⭐ | Cơ bản: mô phỏng, duyệt, sắp xếp |
| L2 | Silver | ⭐⭐ | Nền tảng HSG quốc gia / ICPC: prefix sum, chặt nhị phân, BFS/DFS |
| L3 | Gold | ⭐⭐⭐ | DP chuẩn, Dijkstra, DSU, cây cơ bản |
| L4 | Platinum | ⭐⭐⭐⭐ | Segment tree nâng cao, HLD, centroid, CHT |
| L5 | Advanced | ⭐⭐⭐⭐⭐ | Flow nâng cao, suffix automaton, FFT, tối ưu DP chuyên sâu |

## 2. Nhóm A — Nền tảng & kỹ thuật cơ bản

| Chủ đề | Mức | Dấu hiệu trong code (C++) | Cách visualize phù hợp |
|---|---|---|---|
| Độ phức tạp thời gian | L1 | Vòng lặp lồng nhau, đối chiếu n với giới hạn đề | Biểu đồ số phép tính theo n, cảnh báo TLE |
| Mô phỏng (simulation) | L1 | Vòng lặp theo thời gian/bước, cập nhật trạng thái | Timeline trạng thái từng bước |
| Duyệt toàn bộ / quay lui | L1 | Hàm đệ quy `solve(i)` có thử–hoàn tác, `next_permutation`, duyệt tập con `for mask < (1<<n)` | Cây đệ quy, đánh dấu nhánh bị cắt |
| Sắp xếp & comparator | L1–L2 | `sort(...)`, lambda so sánh, `struct` có `operator<` | Mảng dạng cột, hoán đổi phần tử |
| Set / map | L1 | `set`, `map`, `multiset`, `unordered_map` | Cây cân bằng / bảng băm thu gọn |
| Tham lam (greedy) | L1–L2 | Sắp xếp rồi chọn tuần tự, `priority_queue` chọn tốt nhất | Danh sách ứng viên, đánh dấu lựa chọn |
| Prefix sum (1D/2D), mảng hiệu | L2 | `pre[i] = pre[i-1] + a[i]`, truy vấn `pre[r] - pre[l-1]`, `diff[l]++, diff[r+1]--` | Mảng gốc + mảng prefix song song, tô đoạn truy vấn |
| Hai con trỏ | L2 | Hai chỉ số `l`, `r` cùng tăng, `while` lồng | Mảng với 2 mũi tên di chuyển |
| Chặt nhị phân trên mảng | L2 | `lo`, `hi`, `mid = (lo+hi)/2`, `lower_bound`, `upper_bound` | Trục số thu hẹp khoảng |
| Chặt nhị phân kết quả | L2 | Hàm `check(mid)` trả `bool` + vòng chặt nhị phân | Trục đáp án, tô vùng true/false |
| Nén toạ độ | L2 | `sort` + `unique` + `lower_bound` để đánh lại chỉ số | Bảng ánh xạ giá trị → chỉ số |
| Phép toán bit | L2 | `&`, `|`, `^`, `<<`, `__builtin_popcount`, `x & -x` | Lưới bit 0/1 |
| Stack đơn điệu | L3 | `while (!st.empty() && a[st.top()] >= a[i]) st.pop();` | Stack dọc, phần tử bị pop mờ dần |
| Sliding window / deque đơn điệu | L3 | `deque`, pop back khi kém hơn, pop front khi ra khỏi cửa sổ | Cửa sổ trượt trên mảng + deque |
| Meet in the middle | L3 | Chia đôi tập, liệt kê `2^(n/2)` tổ hợp mỗi nửa, sort + tìm kiếm | Hai danh sách con, nối cặp khớp |
| Tìm kiếm tam phân | L3 | `m1 = l + (r-l)/3`, `m2 = r - (r-l)/3`, lặp ~100 lần với số thực | Đồ thị hàm unimodal, thu hẹp khoảng |
| Bài tương tác | L3 | `cout << "? "` + `flush`/`endl`, đọc phản hồi | Hội thoại hỏi–đáp với judge |
| Ngẫu nhiên hoá | L4 | `mt19937 rng(chrono...)`, `shuffle` | Phân phối kết quả qua nhiều lần chạy |

## 3. Nhóm B — Cấu trúc dữ liệu

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| Hàng đợi ưu tiên (heap) | L2 | `priority_queue`, `greater<>` | Cây heap nhị phân |
| DSU (Disjoint Set Union) | L3 | `find(x)` có nén đường `p[x] = find(p[x])`, `unite`, `sz[]`/`rank[]` | Rừng cây, mũi tên trỏ cha, hiệu ứng nén đường |
| Fenwick tree (BIT) | L3 | `i += i & -i`, `i -= i & -i` | Mảng + các đoạn phụ trách của từng ô |
| Sparse table | L3 | `st[k][i] = min(st[k-1][i], st[k-1][i + (1<<(k-1))])`, `__lg` | Bảng tầng 2^k, hai đoạn phủ truy vấn |
| Segment tree | L3–L4 | Mảng kích thước `4*n`, `build(2*id, l, mid)`, `update`, `query` đệ quy | **Vẽ thành cây** (không phải mảng phẳng), tô nút được thăm |
| Segment tree lazy | L4 | `lazy[]`, hàm `push`/`down` | Cây + nhãn lazy chờ đẩy xuống |
| Segment tree động / thưa | L4 | Cấp phát nút theo `cnt++`, con `L[]`, `R[]` | Cây chỉ hiện nút đã tạo |
| Segment tree 2D / bản bền | L5 | Mảng gốc theo phiên bản `root[ver]` | Nhiều cây chia sẻ nút |
| Sqrt decomposition | L4 | `block = sqrt(n)`, `blk[i / block]` | Mảng chia khối, giá trị tổng hợp mỗi khối |
| Thuật toán Mo | L4 | Sort truy vấn theo `(l / block, r)`, hàm `add`/`remove` | Hai con trỏ l, r di chuyển giữa các truy vấn |
| Treap | L5 | `struct` có `prior` ngẫu nhiên, `split`, `merge` | Cây vừa BST theo key vừa heap theo priority |
| Ordered set (PBDS) | L4 | `tree<..., tree_order_statistics_node_update>`, `find_by_order` | Cây cân bằng có kích thước cây con |
| Min stack / min queue | L3 | Stack lưu cặp (giá trị, min) | Hai stack song song |

## 4. Nhóm C — Quy hoạch động (DP)

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| DP cơ bản / đệ quy có nhớ | L3 | Mảng `dp[]`, `memo[]`, kiểm tra `if (dp[x] != -1) return dp[x]` | Cây đệ quy → DAG, đánh dấu nút dùng lại từ cache |
| Knapsack (cái túi) | L3 | `dp[w] = max(dp[w], dp[w - wt] + val)`, lặp ngược w | Bảng DP, mũi tên phụ thuộc |
| Đường đi trên lưới | L3 | `dp[i][j]` từ `dp[i-1][j]`, `dp[i][j-1]` | Heatmap lưới + mũi tên |
| LIS | L3 | `lower_bound` trên mảng `tails` | Mảng tails thay đổi theo từng phần tử |
| Bitmask DP | L3 | `dp[1 << n]`, `mask & (1 << i)`, `mask | (1 << i)` | Lưới bit + bảng trạng thái |
| DP đoạn (range/interval) | L3 | Lặp theo `len`, `dp[l][r]` từ `dp[l][k]` và `dp[k+1][r]` | Bảng tam giác điền theo đường chéo |
| Digit DP | L3 | `dp[pos][tight][...]`, chuyển số thành chuỗi chữ số | Cây chữ số với cờ tight |
| DP trên cây | L3 | DFS trả về `dp[u][0/1]`, gộp con | Cây, mỗi nút hiện vector dp |
| DP đổi gốc (rerooting) | L4 | Hai lượt DFS: lên và xuống | Hai pha tô màu trên cây |
| SOS DP | L4 | `for i: for mask: if (mask >> i & 1) f[mask] += f[mask ^ (1<<i)]` | Siêu khối bit theo từng chiều |
| DP chia để trị | L5 | Hàm `compute(l, r, optl, optr)` | Bảng với vùng opt thu hẹp |
| Tối ưu Knuth | L5 | Mảng `opt[i][j]` giới hạn vòng k | Bảng + vùng k được duyệt |
| Convex Hull Trick / Li Chao | L4–L5 | Lưu đường thẳng `(m, b)`, hàm `bad()` so sánh tích chéo, cây Li Chao | Đồ thị các đường thẳng + bao dưới |
| Lũy thừa ma trận | L4 | `struct Matrix`, nhân 3 vòng lặp, lũy thừa nhị phân | Ma trận chuyển trạng thái |
| DP broken profile | L5 | `dp[col][mask]` lát gạch | Lưới với profile đang xét |

## 5. Nhóm D — Đồ thị

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| Biểu diễn đồ thị | L1 | `vector<int> adj[N]`, đọc `u v` rồi `push_back` | Vẽ đồ thị từ input chuẩn CP |
| DFS / flood fill | L2 | Đệ quy `dfs(u)` + `visited[]`, duyệt 4 hướng `dx[]`, `dy[]` | Tô màu đỉnh theo thứ tự thăm, stack đệ quy |
| BFS / đường đi ngắn không trọng số | L2–L3 | `queue`, `dist[v] = dist[u] + 1` | Lan theo lớp, hàng đợi hiển thị bên cạnh |
| 0-1 BFS | L4 | `deque`, `push_front` khi trọng số 0 | Deque hai đầu |
| Dijkstra | L3 | `priority_queue` cặp (dist, đỉnh) với `greater`, `if (d > dist[u]) continue;` | Bảng dist + heap + cạnh được relax |
| Bellman-Ford / chu trình âm | L3 | Lặp n−1 lần qua toàn bộ cạnh | Bảng dist qua từng vòng |
| Floyd-Warshall | L3 | Ba vòng `k, i, j` với `d[i][k] + d[k][j]` | Ma trận khoảng cách theo k |
| Sắp xếp topo | L3 | Mảng bậc vào + `queue` (Kahn) hoặc thứ tự hậu DFS | Đỉnh được gỡ dần theo bậc vào |
| Cây khung nhỏ nhất (Kruskal / Prim) | L3 | Sort cạnh + DSU / `priority_queue` cạnh | Cạnh được chọn/loại |
| Đồ thị hàm (functional graph) | L2–L3 | Mỗi đỉnh một cạnh ra `nxt[u]` | Chu trình + cây treo |
| Tìm chu trình (Floyd thỏ–rùa) | L3 | Hai con trỏ `slow`, `fast` | Hai điểm chạy trên đồ thị |
| SCC (Tarjan / Kosaraju) | L4 | `tin[]`, `low[]`, `timer`, stack đỉnh | Tô màu thành phần, đồ thị nén |
| Cầu & khớp | L4 | `low[u] = min(low[u], tin[v])`, điều kiện `low[v] > tin[u]` | Cạnh/đỉnh nổi bật |
| Chu trình / đường đi Euler | L4 | Hierholzer: xoá cạnh khi đi, stack đường đi | Vẽ dần đường đi |
| 2-SAT | L5 | Đồ thị 2n đỉnh, kiểm tra `comp[x] == comp[x ^ 1]` | Đồ thị suy diễn + SCC |
| Đồ thị hai phía | L3 | Tô màu 0/1 bằng BFS/DFS | Hai cột đỉnh |
| Cặp ghép (Kuhn / Hungarian) | L5 | `mt[]`, `used[]`, `try_kuhn(v)` | Đường tăng luồng xen kẽ |
| Luồng cực đại (Dinic / Edmonds-Karp) | L5 | `cap`, `level[]`, `ptr[]`, cạnh ngược | Mạng dư, luồng trên mỗi cạnh |
| Luồng chi phí nhỏ nhất | L5 | Bellman-Ford/SPFA trên mạng dư có `cost` | Mạng dư + chi phí |

## 6. Nhóm E — Cây

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| Duyệt cây, kích thước cây con | L2 | `dfs(u, parent)`, `sz[u] += sz[v]` | Cây với nhãn sz |
| Đường kính cây | L3 | Hai lượt BFS/DFS từ đỉnh xa nhất | Đường đi dài nhất được tô |
| Euler tour | L3–L4 | `tin[u] = timer++`, `tout[u]` | Cây ↔ mảng phẳng hoá |
| LCA binary lifting | L4 | `up[v][j] = up[up[v][j-1]][j-1]`, hằng `LOG` | Các bước nhảy 2^j |
| LCA qua Euler tour + RMQ | L4 | Mảng `euler[]`, `first[]`, sparse table | Mảng Euler + đoạn truy vấn |
| Small-to-large | L4 | `if (s[a].size() < s[b].size()) swap(...)` | Gộp tập nhỏ vào tập lớn |
| Heavy-Light Decomposition | L4–L5 | `heavy[]`, `head[]`, `pos[]` | Chuỗi nặng tô màu, ánh xạ sang segment tree |
| Centroid decomposition | L5 | `removed[]`, tìm centroid theo `sz` | Cây centroid lồng nhau |
| Virtual tree | L5 | Sort theo `tin`, thêm LCA kề nhau | Cây rút gọn |
| Kruskal reconstruction tree | L5 | Tạo đỉnh mới khi hợp hai thành phần | Cây nhị phân hợp nhất |

## 7. Nhóm F — Toán

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| GCD / Euclid mở rộng | L2–L3 | `__gcd`, `gcd(b, a % b)`, hàm trả về `(x, y)` | Chuỗi phép chia |
| Sàng Eratosthenes / sàng tuyến tính | L2–L3 | `for (j = i*i; j <= n; j += i)`, mảng `lp[]`, `primes` | Lưới số bị gạch |
| Phân tích thừa số | L3 | Chia thử tới `i*i <= n`, hoặc dùng `spf[]` | Cây phân tích |
| Lũy thừa nhị phân | L3 | `while (b) { if (b & 1) ...; a = a*a % MOD; b >>= 1; }` | Bit của số mũ + bình phương dần |
| Nghịch đảo modulo | L3 | `power(a, MOD - 2)` | — |
| Tổ hợp mod p | L3 | `fact[]`, `inv_fact[]`, hàm `C(n, k)` | Tam giác Pascal |
| Phi Euler, số ước | L3 | `phi[i]`, công thức nhân tính | Bảng giá trị |
| Định lý số dư Trung Hoa | L5 | Ghép cặp đồng dư | Trục số đồng dư |
| Bao hàm–loại trừ | L4 | Duyệt `mask`, dấu theo `popcount` lẻ/chẵn | Biểu đồ Venn |
| Catalan, chia kẹo Euler (stars & bars), Burnside | L4–L5 | Công thức tổ hợp đặc trưng | Hình minh hoạ đếm |
| Lý thuyết trò chơi (Nim, Sprague-Grundy) | L4 | `grundy[]`, `mex`, XOR các đống | Đồ thị trạng thái thắng/thua |
| FFT / NTT | L5 | `complex<double>`, đảo bit, `root` mod 998244353 | Cây butterfly |
| Khử Gauss | L5 | Chọn pivot, trừ hàng | Ma trận biến đổi theo bước |
| Xác suất / kỳ vọng | L4 | `dp` trên phân số mod | Cây xác suất |

## 8. Nhóm G — Xử lý chuỗi

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| Hash chuỗi | L3 | `h[i] = h[i-1] * BASE + s[i]` mod, `pw[]` | Cửa sổ so sánh hash |
| KMP / hàm tiền tố | L4 | `pi[i]`, `while (j > 0 && s[i] != s[j]) j = pi[j-1];` | Chuỗi + mũi tên lùi j |
| Z-function | L4 | `z[i] = min(r - i + 1, z[i - l])`, hộp `[l, r]` | Z-box trên chuỗi |
| Trie | L3 | `nxt[node][26]`, `cnt++` | Cây ký tự |
| Aho-Corasick | L5 | Trie + liên kết `fail`/`link` dựng bằng BFS | Trie + cạnh fail |
| Suffix array + LCP | L5 | Sort theo cặp hạng, gấp đôi `k <<= 1`, Kasai | Bảng hậu tố sắp xếp |
| Manacher | L4 | `d1[]`, `d2[]` | Tâm và bán kính palindrome |
| Suffix automaton | L5 | `len[]`, `link[]`, `next[]` map | Đồ thị trạng thái |
| Xoay nhỏ nhất / Lyndon | L5 | Booth / Duval | Chuỗi vòng |

## 9. Nhóm H — Hình học

| Chủ đề | Mức | Dấu hiệu trong code | Cách visualize |
|---|---|---|---|
| Tích có hướng, hướng ba điểm | L4 | `cross(a, b) = a.x*b.y - a.y*b.x` | Mặt phẳng với vector |
| Giao đoạn thẳng | L4 | So dấu các tích chéo | Hai đoạn + điểm giao |
| Diện tích đa giác (shoelace), định lý Pick | L4 | Tổng `x[i]*y[i+1] - x[i+1]*y[i]` | Tam giác quạt |
| Bao lồi (Andrew / Graham) | L4 | Sort điểm, pop khi `cross <= 0` | Bao lồi dựng dần |
| Sweep line | L4 | Sort sự kiện theo x, `set` trạng thái | Đường quét di chuyển |
| Điểm trong đa giác lồi O(log n) | L5 | Chặt nhị phân theo góc | Quạt tam giác |
| Cặp điểm gần nhất | L5 | Chia để trị hoặc quét với `set` | Dải giữa |
| Giao nửa mặt phẳng, đường tròn bao nhỏ nhất | L5 | Deque nửa mặt phẳng; thuật toán Welzl ngẫu nhiên | Miền giao / đường tròn |
| Hình chữ nhật (Bronze) | L1 | Toạ độ góc, giao hai hình chữ nhật | Lưới toạ độ |

## 10. Nhóm I — Chủ đề khác (cp-algorithms "Miscellaneous", CSES)

- Thống kê thứ k O(n), MEX, đoạn con tổng lớn nhất (Kadane), RMQ.
- Lập lịch công việc (1 máy, 2 máy – Johnson, theo deadline).
- Josephus, 15-puzzle, cây Stern-Brocot.
- Bài xây dựng (constructive), bài tương tác.

## 11. Nhóm bài CSES (dùng làm bộ test cho bộ nhận diện)

Introductory (24) · Sorting & Searching (35) · Dynamic Programming (23) · Graph Algorithms (36) · Range Queries (25) · Tree Algorithms (16) · Mathematics (37) · String Algorithms (21) · Geometry (16) · Advanced Techniques (25) · Sliding Window (11) · Interactive (6) · Bitwise Operations (11) · Construction (8) · Advanced Graph (28) · Counting (18) · Additional I (30) · Additional II (30). Tổng 400 bài.

Gợi ý: lấy lời giải mẫu của mỗi nhóm làm dữ liệu gán nhãn "kỹ thuật được dùng" để huấn luyện/kiểm thử bộ nhận diện.

## 12. Ghi chú cho thiết kế bộ nhận diện kiến thức

1. **Kết hợp nhiều tín hiệu**: tên biến (`dp`, `seg`, `par`, `low`) dễ đoán nhưng dễ sai; cấu trúc (`i & -i`, `4*n` + đệ quy `2*id`) đáng tin hơn; hành vi lúc chạy (mẫu truy cập mảng) đáng tin nhất.
2. **Phân tầng**: một đoạn code thường dùng nhiều kỹ thuật lồng nhau (ví dụ chặt nhị phân kết quả + BFS trong `check`). Output nên là cây kỹ thuật, không phải một nhãn duy nhất.
3. **Gắn mức độ khó (L1–L5)** để gợi ý lộ trình học tiếp.
4. **Liên kết lý thuyết**: mỗi nhãn trỏ tới bài tương ứng trên cp-algorithms / USACO Guide / VNOI Wiki và bài tập CSES.

## Nguồn

- cp-algorithms.com — mục lục toàn bộ bài viết
- usaco.guide — module Bronze, Silver, Gold, Platinum
- cses.fi/problemset — danh mục 400 bài
- wiki.vnoi.info — thang 1–5 sao (trang mục lục thuật toán không truy cập được lúc tổng hợp)
