#include <bits/stdc++.h>
using namespace std;
int par[100005];
int find(int x){ return par[x]==x?x:par[x]=find(par[x]); }
int main(){ int n,m; cin>>n>>m; vector<array<int,3>> edges(m);
  for(auto &e:edges) cin>>e[1]>>e[2]>>e[0];
  sort(edges.begin(),edges.end()); iota(par,par+n+1,0); long long cost=0;
  for(auto [w,a,b]:edges){ a=find(a); b=find(b); if(a!=b){ par[a]=b; cost+=w; } }
  cout<<cost; }
