// Kiểm tra xâu đối xứng bằng deque (không phải 0-1 BFS dù có push_front)
#include <bits/stdc++.h>
using namespace std;

int main() {
    string s;
    cin >> s;
    deque<char> dq;
    for (char c : s) dq.push_front(c);
    bool ok = true;
    for (char c : s) {
        if (dq.front() != c) ok = false;
        dq.pop_front();
    }
    cout << (ok ? "YES" : "NO") << "\n";
}
