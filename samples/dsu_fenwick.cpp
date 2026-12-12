#include <bits/stdc++.h>
using namespace std;
int p[100], sz[100], bit[100], n;
int find(int x) { return p[x] == x ? x : p[x] = find(p[x]); }
void unite(int a, int b) {
    a = find(a); b = find(b);
    if (a == b) return;
    if (sz[a] < sz[b]) swap(a, b);
    p[b] = a; sz[a] += sz[b];
}
void upd(int i, int v) { for (; i <= n; i += i & -i) bit[i] += v; }
int sum(int i) { int s = 0; for (; i > 0; i -= i & -i) s += bit[i]; return s; }
int main() {
    n = 6;
    for (int i = 1; i <= n; i++) { p[i] = i; sz[i] = 1; }
    unite(1, 2); unite(3, 4); unite(2, 4);
    for (int i = 1; i <= n; i++) upd(i, i);
    printf("%d %d\n", find(4), sum(5));
}
