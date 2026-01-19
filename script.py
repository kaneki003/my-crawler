# from pathlib import Path
import re
import scrapy
import math
import tiktoken
import json


class Chunker:
    tokenizer = tiktoken.get_encoding("cl100k_base")
    CHUNK_SIZE = 600
    OVERLAP = 100
    MIN_CHUNK_SIZE = 200
    CHUNK_INDEX = 0

    def __init__(self, chunk_size=600, overlap=100, min_chunk_size=200):
        self.CHUNK_SIZE = chunk_size
        self.OVERLAP = overlap
        self.MIN_CHUNK_SIZE = min_chunk_size

    def token_count(self, text):
        return len(self.tokenizer.encode(text))

    def emit_chunk(self, text, document):
        chunk = {
            "chunk_index": self.CHUNK_INDEX,
            "url": document["url"],
            "relevance_score": document["score"],
            "text": text,
        }
        self.CHUNK_INDEX += 1
        with open("training_chunks.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    def get_overlap_text(self, text):
        tokens = self.tokenizer.encode(text)
        if len(tokens) <= self.OVERLAP:
            return text
        overlap_tokens = tokens[-self.OVERLAP :]
        return self.tokenizer.decode(overlap_tokens)

    def chunk_text(self):
        with open("clean_docs.jsonl", "r", encoding="utf-8") as f:
            for line in f:
                entry = json.loads(line)
                current_chunk_text = ""
                current_chunk_tokens = 0

                for paragraph in entry["plain_text"].split("\n\n"):
                    paragraph_tokens = self.token_count(paragraph)

                    if current_chunk_tokens + paragraph_tokens <= self.CHUNK_SIZE:
                        current_chunk_text += paragraph + "\n\n"
                        current_chunk_tokens += paragraph_tokens

                    else:
                        if current_chunk_tokens >= self.MIN_CHUNK_SIZE:
                            self.emit_chunk(current_chunk_text.strip(), entry)

                        current_chunk_text = (
                            self.get_overlap_text(current_chunk_text)
                            + "\n\n"
                            + paragraph
                            + "\n\n"
                        )
                        current_chunk_tokens = self.token_count(current_chunk_text)

                if current_chunk_tokens >= self.MIN_CHUNK_SIZE:
                    self.emit_chunk(current_chunk_text.strip(), entry)


chunker = Chunker()
chunker.chunk_text()


class HTMLCleaner:
    # TODO: Table, Code handling to be added
    BLOCK_TEXT_TAGS = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "li"}
    IGNORE_TAGS = {
        "script",
        "style",
        "noscript",
        "iframe",
        "footer",
        "nav",
        "form",
        "head",
        "meta",
        "link",
        "title",
        "base",
        "comment",
    }

    def __init__(self, html_content):
        self.html_content = html_content
        self.h_tags = []
        self.p_tags = []
        self.span_tags = []
        self.plain_text = ""
        self.clean()

    def clean(self):
        self.h_tags = self.html_content.css(
            "h1::text, h2::text, h3::text, h4::text, h5::text, h6::text"
        ).getall()
        self.p_tags = self.html_content.css("p::text").getall()
        self.span_tags = self.html_content.css("span::text").getall()

    def header_prefix(self, tag):
        level = int(tag[1])
        return "#" * level + " "

    def serialize(self, node):
        tag = node.xpath("name()").get()
        if tag in self.IGNORE_TAGS:
            return
        elif tag in self.BLOCK_TEXT_TAGS:
            # Extract only direct text content, not from ignored child elements
            text_content = self._extract_clean_text(node)
            if text_content:
                if tag[0] == "h":
                    self.plain_text += self.header_prefix(tag) + text_content
                else:
                    self.plain_text += text_content
                self.plain_text += "\n\n"
        else:
            for child in node.xpath("./*"):
                self.serialize(child)

    def _extract_clean_text(self, node):
        """Extract text content while ignoring text from ignored tags"""
        # Get all text nodes that are not descendants of ignored tags
        ignored_tags_xpath = " or ".join(
            [f"ancestor::{tag}" for tag in self.IGNORE_TAGS]
        )
        clean_text_nodes = node.xpath(f".//text()[not({ignored_tags_xpath})]")
        text_content = " ".join(
            text.get().strip() for text in clean_text_nodes if text.get().strip()
        )
        return text_content

    def index(self, url, score, root_node):
        self.serialize(root_node)
        entry = {"url": url, "score": score, "plain_text": self.plain_text}

        with open("clean_docs.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


class RelevanceScorer:
    words: set
    phrases: set
    html_cleaner: HTMLCleaner
    score = 0

    def __init__(self, words, html_cleaner, phrases=None):
        self.words = words
        self.phrases = phrases
        self.html_cleaner = html_cleaner

    def tokenize(self, text):
        return re.findall(r"\b\w+\b", text)

    # TODO: implement phrase scoring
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
    start_urls = [
        "https://en.wikipedia.org/wiki/Stranger_Things",
        "https://strangerthings.fandom.com/wiki/Stranger_Things",
        "https://www.netflix.com/tudum/stranger-things",
        "https://www.imdb.com/title/tt4574334/",
        "https://www.rottentomatoes.com/tv/stranger_things",
        "https://www.britannica.com/topic/Stranger-Things",
        "https://www.netflix.com/tudum/articles/stranger-things-season-1-recap",
        "https://www.netflix.com/tudum/articles/stranger-things-season-4-recap",
        "https://lareviewofbooks.org/article/stranger-things-season-one/",
        "https://vocal.media/critique/stranger-things-critical-reception-and-cultural-impact",
        "https://sites.psu.edu/ananyar/2020/11/08/stranger-things-as-a-cultural-phenomenon/",
        "https://post45.org/sections/contemporaries-essays/stranger-things/",
        "https://scholarworks.iu.edu/dspace/items/c29420de-da4d-4cf5-a6d6-689ce3f65624",
    ]
    keywords: set = {
        "stranger",
        "things",
        "duffer",
        "time",
        "travel",
        "eleven",
        "hopper",
        "will",
        "demogorgon",
        "millie",
        "caleb",
        "gaten",
        "noah",
        "finn",
        "dustin",
        "hawkins",
        "joyce",
        "byers",
        "science",
        "fiction",
        "tv",
        "series",
        "netflix",
        "season",
        "episode",
        "winona",
        "ryan",
        "robin",
        "steve",
        "nancy",
        "jonathan",
        "mike",
        "lucas",
        "max",
        "brenner",
        "vecna",
        "murray",
        "sci",
        "fi",
        "supernatural",
        "horror",
        "thriller",
        "mystery",
        "upside",
        "down",
        "monster",
        "portal",
        "dimension",
        "telekinesis",
        "psychic",
        "experiment",
        "laboratory",
        "government",
        "conspiracy",
        "eighties",
        "retro",
        "nostalgia",
        "arcade",
        "bicycle",
        "walkie",
        "talkie",
        "teenagers",
        "kids",
        "friendship",
        "adventure",
        "suspense",
        "drama",
        "ryder",
        "harbour",
        "matarazzo",
        "schnapp",
        "wolfhard",
        "brown",
        "indiana",
        "midwest",
        "small",
        "town",
        "disappearance",
        "search",
        "rescue",
        "shadow",
        "mind",
        "flayer",
    }
    depth = {}
    parent = {}
    depth_limit = 1

    def parse(self, response):
        # page = response.url.split("/")[-2] + "-" + response.url.split("/")[-1]
        # filename = f"{page}.html"

        # For start_urls
        if self.depth.get(response.url) is None:
            self.depth[response.url] = 0
            self.parent[response.url] = response.url

        HTMLCleaner_instance = HTMLCleaner(response)
        relevanceScorer = RelevanceScorer(self.keywords, HTMLCleaner_instance)
        score = relevanceScorer.scorer()

        if score > 0.45:
            # HTMLCleaner_instance.serialize(response.xpath("//body"))
            HTMLCleaner_instance.index(response.url, score, response.xpath("//body"))
            # Path(filename).write_bytes(HTMLCleaner_instance.plain_text.encode("utf-8"))
            # print("text :",HTMLCleaner_instance.plain_text)
            all_links = response.css("a::attr(href)").getall()

            for href in all_links:
                if self.depth.get(href) is None:
                    self.parent[href] = response.url
                    (self.depth)[href] = (self.depth)[self.parent[href]] + 1

                    if self.depth[href] > self.depth_limit:
                        continue

                    yield response.follow(
                        href,
                        self.parse,
                        priority=math.ceil(100 * score - 10 * self.depth[href]),
                    )
