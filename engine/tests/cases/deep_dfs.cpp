#include <bits/stdc++.h>
using namespace std;
const int N = 2005;
vector<int> g[N];
int dep[N];
void dfs(int u, int p) {
    for (int v : g[u]) if (v != p) { dep[v] = dep[u] + 1; dfs(v, u); }
}
int main() {
    int n = 60;
    for (int i = 2; i <= n; i++) { g[i - 1].push_back(i); g[i].push_back(i - 1); }
    dfs(1, 0);
    printf("%d\n", dep[n]);
}
