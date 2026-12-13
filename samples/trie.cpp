// Đếm số xâu có tiền tố cho trước bằng trie
#include <bits/stdc++.h>
using namespace std;

const int MAXN = 100005;
int nxt[MAXN][26], cnt[MAXN], sz = 1;

void insert(const string& s) {
    int u = 0;
    for (char c : s) {
        int x = c - 'a';
        if (!nxt[u][x]) nxt[u][x] = sz++;
        u = nxt[u][x];
        cnt[u]++;
    }
}

int query(const string& p) {
    int u = 0;
    for (char c : p) {
        int x = c - 'a';
        if (!nxt[u][x]) return 0;
        u = nxt[u][x];
    }
    return cnt[u];
}

int main() {
    int n;
    cin >> n;
    for (int i = 0; i < n; i++) {
        string s;
        cin >> s;
        insert(s);
    }
    string p;
    cin >> p;
    cout << query(p) << "\n";
}
