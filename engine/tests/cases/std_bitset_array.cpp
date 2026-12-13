#include <bits/stdc++.h>
using namespace std;
array<int, 4> g = {9, 8, 7, 6};
bitset<100000> big;
int main() {
    bitset<8> bs(5);
    bs.set(7);
    array<array<int, 2>, 2> m = {{{1, 2}, {3, 4}}};
    big[3] = 1;
    cout << bs << ' ' << m[1][0] << ' ' << g[0] << ' ' << big.count() << '\n';
}
