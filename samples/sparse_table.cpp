#include <bits/stdc++.h>
using namespace std;
int st[18][100005], a[100005];
int main() {
    int n, q; cin >> n >> q;
    for (int i = 0; i < n; i++) { cin >> a[i]; st[0][i] = a[i]; }
    for (int k = 1; (1 << k) <= n; k++)
        for (int i = 0; i + (1 << k) <= n; i++)
            st[k][i] = min(st[k - 1][i], st[k - 1][i + (1 << (k - 1))]);
    while (q--) { int l, r; cin >> l >> r; int k = __lg(r - l + 1); cout << min(st[k][l], st[k][r - (1 << k) + 1]) << '\n'; }
}
