#include <bits/stdc++.h>
using namespace std;
int f(int a) {
    int r = a * 2;
    return r;
}
int main() {
    int s = 0;
    for (int i = 0; i < 3; i++) {
        int t = i * i;
        s += t;
    }
    int x = f(s);
    int y = f(x);
    cout << s << " " << y << "\n";
}
