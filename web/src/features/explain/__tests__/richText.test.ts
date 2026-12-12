import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { RichText } from "../RichText";

const render = (text: string) => renderToStaticMarkup(createElement(RichText, { text }));

test("HTML trong lời giải thích hiện nguyên văn, không thành thẻ", () => {
  const html = render('<img src=x onerror="alert(1)"> xem [L2] và `<script>alert(1)</script>`');
  expect(html).not.toMatch(/<img|<script/);
  expect(html).toContain("&lt;img src=x");
  expect(html).toContain("<code>&lt;script&gt;alert(1)&lt;/script&gt;</code>");
});

test("trích dòng, đoạn dòng và bước thành nút", () => {
  const html = render("Ở [L3-L5] rồi [L7], tới [S4].");
  expect(html.match(/<button class="cite"/g)).toHaveLength(3);
  expect(html).toContain("dòng 3–5");
  expect(html).toContain("dòng 7");
  expect(html).toContain("bước 4");
});
