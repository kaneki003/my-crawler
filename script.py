from pathlib import Path
import scrapy


class MySpider(scrapy.Spider):
    name = "MySpider"
    start_urls = [
        "https://en.wikipedia.org/wiki/Stranger_Things"
    ]
    depth = {}
    parent = {}
    depth_limit = 0

    def parse(self, response):
        page = response.url.split("/")[-2]
        filename = f"{page}.html"

        # For start_urls 
        if(self.depth.get(response.url) is None):
            self.depth[response.url]=0
            self.parent[response.url]=response.url
        
        Path(filename).write_bytes(response.body)
        all_links = response.css("a::attr(href)").getall()

        for href in all_links:
            if(self.depth.get(href) is None):
                self.parent[href]=response.url
                (self.depth)[href]=(self.depth)[self.parent[href]]+1

                if(self.depth[href] > self.depth_limit): 
                    continue

                yield response.follow(href, self.parse)