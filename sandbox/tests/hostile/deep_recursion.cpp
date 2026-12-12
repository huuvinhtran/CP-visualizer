// Bài hợp lệ: đệ quy sâu 1 triệu tầng (DFS trên đường thẳng) phải chạy được.
#include <cstdio>
long long dfs(int u, int n) { volatile char pad[64]; pad[0] = (char)u; return u == n ? 0 : 1 + dfs(u + 1, n) + pad[0] * 0; }
int main() { printf("%lld\n", dfs(0, 1000000)); }
