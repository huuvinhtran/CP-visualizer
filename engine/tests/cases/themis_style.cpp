#pragma GCC optimize("O3,unroll-loops")
#pragma GCC target("avx2")
#include <bits/stdc++.h>
#define int long long
using namespace std;
signed main() {
    ios::sync_with_stdio(false); cin.tie(nullptr);
    freopen("BAI1.INP", "r", stdin);
    std::freopen("BAI1.OUT", "w", stdout);
    int n; cin >> n;
    int s = 0;
    for (int i = 1; i <= n; i++) {
        int x; cin >> x;
        s += x;
    }
    cout << s << '\n';
    return 0;
}
