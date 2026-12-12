#include <bits/stdc++.h>
using namespace std;

const int MAXN = 100005;
int n, q;
int a[MAXN];
long long tree[4 * MAXN];

void build(int id, int l, int r) {
    if (l == r) { tree[id] = a[l]; return; }
    int mid = (l + r) / 2;
    build(2 * id, l, mid);
    build(2 * id + 1, mid + 1, r);
    tree[id] = tree[2 * id] + tree[2 * id + 1];
}

long long query(int id, int l, int r, int u, int v) {
    if (v < l || r < u) return 0;
    if (u <= l && r <= v) return tree[id];
    int mid = (l + r) / 2;
    return query(2 * id, l, mid, u, v) + query(2 * id + 1, mid + 1, r, u, v);
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    cin >> n >> q;
    for (int i = 1; i <= n; i++) cin >> a[i];
    build(1, 1, n);
    while (q--) {
        int u, v;
        cin >> u >> v;
        cout << query(1, 1, n, u, v) << "\n";
    }
    return 0;
}
