// Số đỉnh của bao lồi (thuật toán chuỗi đơn điệu Andrew)
#include <bits/stdc++.h>
using namespace std;

typedef long long ll;
struct P { ll x, y; };

ll cross(P o, P a, P b) {
    return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
}

int main() {
    int n;
    cin >> n;
    vector<P> p(n);
    for (auto& q : p) cin >> q.x >> q.y;
    sort(p.begin(), p.end(), [](P a, P b) { return a.x < b.x || (a.x == b.x && a.y < b.y); });
    vector<P> h;
    for (int t = 0; t < 2; t++) {
        int s = h.size();
        for (auto q : p) {
            while ((int)h.size() >= s + 2 && cross(h[h.size() - 2], h.back(), q) <= 0) h.pop_back();
            h.push_back(q);
        }
        h.pop_back();
        reverse(p.begin(), p.end());
    }
    cout << h.size() << "\n";
}
