"""
AntiAgent Tool — Web Search.
Performs a DuckDuckGo search using headful Playwright and returns structured results.
Uses DuckDuckGo to avoid Google's anti-bot CAPTCHA blocks.
"""

from __future__ import annotations

import asyncio
import urllib.parse
from typing import Any

from server.logger import logger
from server.models import ToolResult
from tools.base_tool import BaseTool


class WebSearchTool(BaseTool):
    name = "web_search"
    description = (
        "Search the web using DuckDuckGo. Returns top results with titles, URLs, and snippets. "
        "Use this for finding information, researching topics, or getting current data."
    )
    is_long_running = True
    parameters_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query to look up",
            },
            "num_results": {
                "type": "integer",
                "description": "Number of results to return (default: 5, max: 10)",
            },
        },
        "required": ["query"],
    }

    async def execute(self, params: dict[str, Any]) -> ToolResult:
        query = params.get("query", "")
        num_results = min(params.get("num_results", 5), 10)

        if not query:
            return ToolResult(success=False, message="No search query provided.")

        # Get browser manager
        from server.main import browser_manager
        if not browser_manager.is_available:
            return ToolResult(
                success=False,
                message="Browser not available. Ensure Playwright is installed (playwright install chromium).",
            )

        page = None
        try:
            page = await browser_manager.new_page()

            # Use DuckDuckGo HTML version (simpler DOM, no anti-bot)
            encoded_query = urllib.parse.quote_plus(query)
            search_url = f"https://duckduckgo.com/?q={encoded_query}&t=h_&ia=web"
            logger.info("Web search: %s", query)

            await page.goto(search_url, wait_until="domcontentloaded", timeout=30000)

            # Wait for search results to appear
            try:
                await page.wait_for_selector("[data-testid='result']", timeout=15000)
            except Exception:
                # Try alternative: wait for any result links
                try:
                    await page.wait_for_selector("article", timeout=10000)
                except Exception:
                    pass

            await asyncio.sleep(2)  # Let dynamic content settle

            # Extract results from DuckDuckGo
            results = await page.evaluate("""(maxResults) => {
                const items = [];
                
                // DuckDuckGo result items
                const resultEls = document.querySelectorAll('[data-testid="result"]');
                for (let i = 0; i < Math.min(resultEls.length, maxResults); i++) {
                    const el = resultEls[i];
                    const titleEl = el.querySelector('h2 a, [data-testid="result-title-a"]');
                    const snippetEl = el.querySelector('[data-result="snippet"], [data-testid="result-snippet"]');
                    
                    if (titleEl) {
                        items.push({
                            title: titleEl.textContent.trim(),
                            url: titleEl.href || '',
                            snippet: snippetEl ? snippetEl.textContent.trim() : '',
                        });
                    }
                }
                
                // Fallback: generic article-based extraction
                if (items.length === 0) {
                    const articles = document.querySelectorAll('article');
                    for (let i = 0; i < Math.min(articles.length, maxResults); i++) {
                        const a = articles[i];
                        const link = a.querySelector('a[href]');
                        const h2 = a.querySelector('h2');
                        if (link && h2) {
                            const snippet = a.textContent.replace(h2.textContent, '').trim().substring(0, 200);
                            items.push({
                                title: h2.textContent.trim(),
                                url: link.href,
                                snippet: snippet,
                            });
                        }
                    }
                }

                // Last resort fallback
                if (items.length === 0) {
                    const links = document.querySelectorAll('a.result__a, a[data-testid]');
                    for (let i = 0; i < Math.min(links.length, maxResults); i++) {
                        const a = links[i];
                        if (a.href && !a.href.includes('duckduckgo.com')) {
                            items.push({
                                title: a.textContent.trim(),
                                url: a.href,
                                snippet: '',
                            });
                        }
                    }
                }

                return items;
            }""", num_results)

            await page.close()

            if not results:
                return ToolResult(
                    success=False,
                    message=f"No results found for: {query}",
                )

            # Format results as readable text
            lines = [f"Search results for: {query}\n"]
            for i, r in enumerate(results, 1):
                lines.append(f"{i}. {r['title']}")
                lines.append(f"   {r['url']}")
                if r.get("snippet"):
                    lines.append(f"   {r['snippet'][:150]}")
                lines.append("")

            return ToolResult(
                success=True,
                message="\n".join(lines),
                data={"query": query, "results": results, "count": len(results)},
            )

        except Exception as e:
            logger.error("Web search error: %s", e, exc_info=True)
            if page:
                await browser_manager.screenshot_on_error(page, "web_search")
                try:
                    await page.close()
                except Exception:
                    pass
            return ToolResult(success=False, message=f"Search failed: {e}")
