from pathlib import Path
import re
import scrapy
import math

class HTMLCleaner:
    h_tags = []
    p_tags = []
    span_tags = []

    def __init__(self, html_content):
        self.html_content = html_content
        self.clean()
    
    def clean(self):
        self.h_tags = self.html_content.css("h1::text, h2::text, h3::text, h4::text, h5::text, h6::text").getall()
        self.p_tags = self.html_content.css("p::text").getall()
        self.span_tags = self.html_content.css("span::text").getall()

class RelevanceScorer:
    words: set
    phrases: set
    html_cleaner: HTMLCleaner
    score = 0

    def __init__ (self, words, html_cleaner, phrases = None):
        self.words = words
        self.phrases = phrases
        self.html_cleaner = html_cleaner

    def tokenize(self, text):
        return re.findall(r"\b\w+\b", text)
    
    def section_score(self, text, freq_cap=5):
        tokens = self.tokenize(text)
        score = 0.0
        for word in self.words:
            count = tokens.count(word)
            score += count / (count + freq_cap)
        
        return score / math.log(len(tokens) + 2)

    def evaluateText(self, text):
        tokens = re.findall(r"\b\w+\b", text)
        token_set = set(tokens)
        return len(token_set & self.words) / len(self.words)

    def scorer(self):
        h_content = " ".join(self.html_cleaner.h_tags)
        p_content = " ".join(self.html_cleaner.p_tags)
        span_content = " ".join(self.html_cleaner.span_tags)

        h_score = self.section_score(h_content.lower())
        p_score = self.section_score(p_content.lower())
        span_score = self.section_score(span_content.lower())

        return h_score * 0.5 + p_score * 0.3 + span_score * 0.2



class MySpider(scrapy.Spider):
    name = "MySpider"
    start_urls = ["https://en.wikipedia.org/wiki/Stranger_Things"]
    keywords: set = {"stranger", "things", "duffer", "time", "travel", "eleven", "hopper", "will", "demogorgon", "millie", "caleb", "gaten", "noah", "finn", "dustin", "hawkins", "joyce", "byers", "science", "fiction", "tv", "series", "netflix", "season", "episode", "winona", "ryan", "robin", "steve", "nancy", "jonathan", "mike", "lucas", "max", "brenner", "vecna", "murray", "sci", "fi", "supernatural", "horror", "thriller", "mystery", "upside", "down", "monster", "portal", "dimension", "telekinesis", "psychic", "experiment", "laboratory", "government", "conspiracy", "eighties", "retro", "nostalgia", "arcade", "bicycle", "walkie", "talkie", "teenagers", "kids", "friendship", "adventure", "suspense", "drama", "ryder", "harbour", "matarazzo", "schnapp", "wolfhard", "brown", "indiana", "midwest", "small", "town", "disappearance", "search", "rescue", "shadow", "mind", "flayer"}
    depth = {}
    parent = {}
    depth_limit = 1

    def parse(self, response):
        page = response.url.split("/")[-2]
        filename = f"{page}.html"

        # For start_urls
        if self.depth.get(response.url) is None:
            self.depth[response.url] = 0
            self.parent[response.url] = response.url

        relevanceScorer = RelevanceScorer(self.keywords, HTMLCleaner(response))
        score = relevanceScorer.scorer()
        print("score :", score)
        if(score > 0.45):
            Path(filename).write_bytes(response.body)
            all_links = response.css("a::attr(href)").getall()

            for href in all_links:
                if self.depth.get(href) is None:
                    self.parent[href] = response.url
                    (self.depth)[href] = (self.depth)[self.parent[href]] + 1

                    if self.depth[href] > self.depth_limit:
                        continue

                    yield response.follow(href, self.parse, priority = math.ceil(100*score - 10*self.depth[href]))
