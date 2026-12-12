#include <bits/stdc++.h>
using namespace std;

int n, m;
char g[6][7];
int d[6][6];
int dx[4] = {1, -1, 0, 0};
int dy[4] = {0, 0, 1, -1};

int main() {
    cin >> n >> m;
    for (int i = 0; i < n; i++) cin >> g[i];
    memset(d, -1, sizeof d);
    queue<pair<int, int>> q;
    q.push({0, 0});
    d[0][0] = 0;
    while (!q.empty()) {
        auto [x, y] = q.front();
        q.pop();
        for (int k = 0; k < 4; k++) {
            int nx = x + dx[k], ny = y + dy[k];
            if (nx < 0 || ny < 0 || nx >= n || ny >= m) continue;
            if (g[nx][ny] == '#' || d[nx][ny] != -1) continue;
            d[nx][ny] = d[x][y] + 1;
            q.push({nx, ny});
        }
    }
    cout << d[n - 1][m - 1] << "\n";
}
