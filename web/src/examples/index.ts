// Ví dụ có sẵn. Tên và mô tả nằm trong file ngôn ngữ (example.<id>.title / .desc).
import sum from "./sum.cpp?raw";
import sumIn from "./sum.in?raw";
import binarySearch from "./binary_search.cpp?raw";
import binarySearchIn from "./binary_search.in?raw";
import bubble from "./bubble_sort.cpp?raw";
import bubbleIn from "./bubble_sort.in?raw";
import fib from "./fibonacci_memo.cpp?raw";
import fibIn from "./fibonacci_memo.in?raw";
import lcs from "./lcs.cpp?raw";
import lcsIn from "./lcs.in?raw";
import gridBfs from "./grid_bfs.cpp?raw";
import gridBfsIn from "./grid_bfs.in?raw";
import divZero from "./divide_by_zero.cpp?raw";
import divZeroIn from "./divide_by_zero.in?raw";
// ví dụ dùng chung với test của engine
import segTree from "../../../samples/segment_tree.cpp?raw";
import segTreeIn from "../../../samples/segment_tree.in?raw";
import dsuFenwick from "../../../samples/dsu_fenwick.cpp?raw";
import dijkstra from "../../../samples/dijkstra.cpp?raw";
import dijkstraIn from "../../../samples/dijkstra.in?raw";
import lis from "../../../samples/lis_binary_search.cpp?raw";
import lisIn from "../../../samples/lis_binary_search.in?raw";

export interface Example {
  id: string;
  code: string;
  stdin: string;
}

export const EXAMPLES: Example[] = [
  { id: "sum", code: sum, stdin: sumIn },
  { id: "binary_search", code: binarySearch, stdin: binarySearchIn },
  { id: "bubble_sort", code: bubble, stdin: bubbleIn },
  { id: "fibonacci_memo", code: fib, stdin: fibIn },
  { id: "lcs", code: lcs, stdin: lcsIn },
  { id: "grid_bfs", code: gridBfs, stdin: gridBfsIn },
  { id: "segment_tree", code: segTree, stdin: segTreeIn },
  { id: "dsu_fenwick", code: dsuFenwick, stdin: "" },
  { id: "dijkstra", code: dijkstra, stdin: dijkstraIn },
  { id: "lis", code: lis, stdin: lisIn },
  { id: "divide_by_zero", code: divZero, stdin: divZeroIn },
];
