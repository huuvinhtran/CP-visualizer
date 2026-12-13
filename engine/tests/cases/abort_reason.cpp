#include <bits/stdc++.h>
using namespace std;
int main() {
    vector<int> v = {1, 2, 3};
    int s = 0;
    for (int i = 0; i <= 3; i++) s += v.at(i);
    cout << s << "\n";
}
