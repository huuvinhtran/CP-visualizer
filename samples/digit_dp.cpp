// Tổng các chữ số của mọi số từ 0 tới N: digit DP
#include <bits/stdc++.h>
using namespace std;

string s;
long long memo[20][2][200];

long long go(int pos, bool tight, int sum) {
    if (pos == (int)s.size()) return sum;
    long long& r = memo[pos][tight][sum];
    if (r != -1) return r;
    r = 0;
    int lim = tight ? s[pos] - '0' : 9;
    for (int d = 0; d <= lim; d++) r += go(pos + 1, tight && d == lim, sum + d);
    return r;
}

int main() {
    cin >> s;
    memset(memo, -1, sizeof memo);
    cout << go(0, 1, 0) << "\n";
}
