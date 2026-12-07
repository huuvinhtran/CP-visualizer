#include <bits/stdc++.h>
using namespace std;
long long big[3] = {1000000000000000001LL, -9007199254740993LL, 42};
int main() {
    long long x = 1000000000000000007LL;
    unsigned long long h = 18446744073709551615ULL;
    vector<long long> v = {9007199254740993LL, 7};
    int small = 5;
    cout << x % 1000 << ' ' << small << ' ' << v[1] << ' ' << big[2] << ' ' << (h & 1) << endl;
}
