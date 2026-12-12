#include <bits/stdc++.h>
using namespace std;
#define pb push_back
#define rep(i,a,b) for(int i=(a);i<(b);i++)
const int N=200005, LOG=18;
vector<int> adj[N]; int up[N][LOG], dep[N];
void dfs(int u,int p){ up[u][0]=p; rep(j,1,LOG) up[u][j]=up[up[u][j-1]][j-1];
  for(int v:adj[u]) if(v!=p){ dep[v]=dep[u]+1; dfs(v,u);} }
int lca(int a,int b){ if(dep[a]<dep[b]) swap(a,b); for(int j=LOG-1;j>=0;j--) if(dep[a]-(1<<j)>=dep[b]) a=up[a][j];
  if(a==b) return a; for(int j=LOG-1;j>=0;j--) if(up[a][j]!=up[b][j]){a=up[a][j];b=up[b][j];} return up[a][0]; }
int main(){ int n,q; cin>>n>>q; rep(i,0,n-1){int a,b;cin>>a>>b;adj[a].pb(b);adj[b].pb(a);} dfs(1,1);
  while(q--){int a,b;cin>>a>>b;cout<<lca(a,b)<<"\n";} }
