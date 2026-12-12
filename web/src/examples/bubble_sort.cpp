#include <bits/stdc++.h>
using namespace std;

int main() {
    int n;
    cin >> n;
    vector<int> a(n);
    for (int &v : a) cin >> v;

    for (int i = 0; i < n - 1; i++) {
        bool swapped = false;
        for (int j = 0; j + 1 < n - i; j++) {
            if (a[j] > a[j + 1]) {
                swap(a[j], a[j + 1]);
                swapped = true;
            }
        }
        if (!swapped) break;
    }
    for (int v : a) cout << v << " ";
    cout << "\n";
}
