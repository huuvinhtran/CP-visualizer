// Số Fibonacci thứ n (n tới 1e18) bằng luỹ thừa ma trận
#include <bits/stdc++.h>
using namespace std;

typedef vector<vector<long long>> Mat;
const long long MOD = 1e9 + 7;

Mat mul(const Mat& a, const Mat& b) {
    int n = a.size();
    Mat c(n, vector<long long>(n, 0));
    for (int i = 0; i < n; i++)
        for (int k = 0; k < n; k++)
            for (int j = 0; j < n; j++)
                c[i][j] = (c[i][j] + a[i][k] * b[k][j]) % MOD;
    return c;
}

Mat power(Mat a, long long p) {
    Mat r = {{1, 0}, {0, 1}};
    while (p > 0) {
        if (p & 1) r = mul(r, a);
        a = mul(a, a);
        p >>= 1;
    }
    return r;
}

int main() {
    long long n;
    cin >> n;
    Mat f = {{1, 1}, {1, 0}};
    cout << power(f, n)[0][1] << "\n";
}
