from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import urllib.request
import re
from datetime import datetime
from xml.etree import ElementTree
from urllib.parse import urlparse, parse_qs

class MovieReference:
    def __init__(self, title, year=None, context=None):
        self.title = title
        self.year = year
        self.context = context

    def to_dict(self):
        return {
            "title": self.title,
            "year": self.year,
            "context": self.context
        }

class Episode:
    def __init__(self, title, published, description, link, movie_references):
        self.title = title
        self.published = published
        self.description = description
        self.link = link
        self.movie_references = movie_references

    def to_dict(self):
        return {
            "title": self.title,
            "published": self.published.isoformat(),
            "description": self.description,
            "link": self.link,
            "movie_references": [ref.to_dict() for ref in self.movie_references]
        }

def extract_movie_references(description):
    if not description:
        return []

    movie_pattern = r'\b([A-Z][\w\s\':,-]+?)(?:\s\((\d{4})\))?\b'
    matches = re.finditer(movie_pattern, description)
    
    references = []
    for match in matches:
        title = match.group(1).strip()
        year = int(match.group(2)) if match.group(2) else None

        # Filter out common non-movie phrases that match the pattern
        if title.lower() in ['top', 'the film vault', 'tfv patreon', 'loaded for bear', 'attys antiques', 'baldywood newsletter', 'comedy confessional']:
            continue

        context = description[max(0, match.start() - 50):min(len(description), match.end() + 50)]
        
        references.append(MovieReference(
            title=title,
            year=year,
            context=context
        ))
    
    return references

def fetch_podcast_feed():
    url = "https://feeds.feedburner.com/TheFilmVault"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            content = response.read()
            print("Feed content received (first 200 chars):", content[:200])
            feed = ElementTree.fromstring(content)
            print("Root tag:", feed.tag)
            print("Child tags:", [child.tag for child in feed[:5]])
            return feed
    except urllib.error.URLError as e:
        print(f"Error fetching feed: {e.reason}")
        return None
    except ElementTree.ParseError as e:
        print(f"Error parsing XML: {e}")
        return None
    except Exception as e:
        print(f"An unexpected error occurred: {str(e)}")
        return None

def parse_episodes(feed):
    episodes = []
    print("Trying RSS 2.0 parsing...")
    channel = feed.find('channel')
    if channel is not None:
        items = channel.findall('item')
        print(f"Found {len(items)} items in RSS channel.")
        for item in items:
            try:
                title = item.find('title').text
                pub_date = item.find('pubDate').text
                published = None
                if pub_date:
                    if pub_date.endswith(' Z'):
                        pub_date = pub_date[:-2] + '+0000'
                    try:
                        published = datetime.strptime(pub_date, '%a, %d %b %Y %H:%M:%S %z')
                    except ValueError:
                        published = datetime.strptime(pub_date, '%a, %d %b %Y %H:%M:%S %Z')

                description_element = item.find('description')
                description = description_element.text if description_element is not None else ""

                link_element = item.find('link')
                link = link_element.text if link_element is not None else ""

                print(f"Processing RSS episode: {title}")
                movie_refs = extract_movie_references(description)
                episode = Episode(title, published, description, link, movie_refs)
                episodes.append(episode)
            except Exception as e:
                print(f"Error processing RSS item: {str(e)}")
                continue
    else:
        print("No <channel> tag found in feed.")
    if not episodes:
        print("No episodes found. Feed structure:")
        print(ElementTree.tostring(feed, encoding='unicode')[:500])
    return episodes

class FilmVaultHandler(BaseHTTPRequestHandler):
    def _set_headers(self, content_type='application/json'):
        self.send_response(200)
        self.send_header('Content-type', content_type)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()

    def do_GET(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path
        
        try:
            if path == '/':
                response = {"message": "Welcome to the Film Vault API"}
                self._set_headers()
                self.wfile.write(json.dumps(response).encode())
            
            elif path == '/episodes':
                print("Fetching episodes...")
                feed = fetch_podcast_feed()
                episodes = parse_episodes(feed)
                print(f"Found {len(episodes)} episodes")
                self._set_headers()
                self.wfile.write(json.dumps([ep.to_dict() for ep in episodes]).encode())
            
            elif path.startswith('/episodes/'):
                episode_number = int(path.split('/')[-1])
                feed = fetch_podcast_feed()
                episodes = parse_episodes(feed)
                
                if 1 <= episode_number <= len(episodes):
                    self._set_headers()
                    self.wfile.write(json.dumps(episodes[episode_number - 1].to_dict()).encode())
                else:
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "Episode not found"}).encode())
            
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Not found"}).encode())
        
        except Exception as e:
            print(f"Error handling request: {str(e)}")
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

def run(server_class=HTTPServer, handler_class=FilmVaultHandler, port=8000):
    server_address = ('', port)
    httpd = server_class(server_address, handler_class)
    print(f"Starting server on port {port}...")
    httpd.serve_forever()

if __name__ == '__main__':
    run() 