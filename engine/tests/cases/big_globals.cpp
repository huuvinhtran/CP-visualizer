#include <bits/stdc++.h>
using namespace std;
const int N = 1000005;
long long fact[N];
bool comp[N];
int main() {
    fact[0] = 1;
    for (int i = 1; i < N; i++) fact[i] = fact[i - 1] * i % 1000000007;
    for (int i = 2; i * i < N; i++)
        if (!comp[i])
            for (int j = i * i; j < N; j += i) comp[j] = true;
    cout << fact[10] << ' ' << comp[91] << endl;
}
