#include <bits/stdc++.h>
using namespace std;
typedef __int128 lll;
unsigned __int128 uu = 5;
int main() {
    __int128 x = 1;
    for (int i = 0; i < 100; i++) x *= 2;
    lll neg = -x;
    long double ld = 2.5L;
    vector<__int128> v = {1, (__int128)1 << 70};
    cout << (long long)(x >> 64) << ' ' << (double)ld << '\n';
}
