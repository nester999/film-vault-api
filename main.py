from http.server import HTTPServer, BaseHTTPRequestHandler
import json
import urllib.request
import re
from datetime import datetime
from xml.etree import ElementTree
from urllib.parse import urlparse, parse_qs
from celery_worker import transcribe_audio_task
from celery.result import AsyncResult
from shared import MovieReference, extract_movies
import os

class Episode:
    def __init__(self, title, published, description, link, movie_references, audio_url=None, transcript=None):
        self.title = title
        self.published = published
        self.description = description
        self.link = link
        self.movie_references = movie_references
        self.audio_url = audio_url
        self.transcript = transcript

    def to_dict(self):
        return {
            "title": self.title,
            "published": self.published.isoformat() if self.published else None,
            "description": self.description,
            "link": self.link,
            "movie_references": [ref.to_dict() for ref in self.movie_references],
            "audio_url": self.audio_url,
            "transcript": self.transcript
        }

feed_cache = None
last_fetch_time = None

def fetch_podcast_feed():
    global feed_cache, last_fetch_time
    if feed_cache and last_fetch_time and (datetime.now() - last_fetch_time).total_seconds() < 3600:
        print("Returning cached feed.")
        return feed_cache

    url = "https://feeds.feedburner.com/TheFilmVault"
    try:
        with urllib.request.urlopen(url, timeout=10) as response:
            content = response.read()
            print("Feed content received (first 200 chars):", content[:200])
            feed = ElementTree.fromstring(content)
            print("Root tag:", feed.tag)
            print("Child tags:", [child.tag for child in feed[:5]])
            feed_cache = feed
            last_fetch_time = datetime.now()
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

                audio_url = None
                enclosure = item.find('enclosure')
                if enclosure is not None:
                    audio_url = enclosure.get('url')

                print(f"Processing RSS episode: {title}")
                movie_refs = extract_movies(description)
                episode = Episode(title, published, description, link, movie_refs, audio_url=audio_url)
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
                for i, episode in enumerate(episodes):
                    transcript_path = f'episode_{i+1}_transcript.json'
                    if os.path.exists(transcript_path):
                        with open(transcript_path, 'r') as f:
                            transcript_data = json.load(f)
                            episode.transcript = transcript_data['transcript']
                            episode.movie_references.extend([MovieReference(**ref) for ref in transcript_data['movies']])
                print(f"Found {len(episodes)} episodes")
                self._set_headers()
                self.wfile.write(json.dumps([ep.to_dict() for ep in episodes]).encode())
            
            elif path.startswith('/episodes/'):
                episode_number = int(path.split('/')[-1])
                feed = fetch_podcast_feed()
                episodes = parse_episodes(feed)
                
                if 1 <= episode_number <= len(episodes):
                    episode = episodes[episode_number - 1]
                    transcript_path = f'episode_{episode_number}_transcript.json'
                    if os.path.exists(transcript_path):
                        with open(transcript_path, 'r') as f:
                            transcript_data = json.load(f)
                            episode.transcript = transcript_data['transcript']
                            episode.movie_references.extend([MovieReference(**ref) for ref in transcript_data['movies']])
                    self._set_headers()
                    self.wfile.write(json.dumps(episode.to_dict()).encode())
                else:
                    self.send_response(404)
                    self.end_headers()
                    self.wfile.write(json.dumps({"error": "Episode not found"}).encode())
            
            elif path.startswith('/transcribe/result/'):
                task_id = path.split('/')[-1]
                result = AsyncResult(task_id)
                response = {
                    'state': result.state,
                    'result': result.result if result.ready() else None
                }
                self._set_headers()
                self.wfile.write(json.dumps(response).encode())

            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Not found"}).encode())
        
        except Exception as e:
            print(f"Error handling request: {str(e)}")
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def do_POST(self):
        parsed_path = urlparse(self.path)
        path = parsed_path.path

        if path == '/transcribe':
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            data = json.loads(post_data)

            episode_number = data.get('episode_number')
            if episode_number is None:
                self.send_response(400)
                self.end_headers()
                self.wfile.write(json.dumps({"error": "episode_number is required"}).encode())
                return

            feed = fetch_podcast_feed()
            episodes = parse_episodes(feed)

            if 1 <= episode_number <= len(episodes):
                episode = episodes[episode_number - 1]
                task = transcribe_audio_task.delay(episode.audio_url, episode_number)
                self._set_headers()
                self.wfile.write(json.dumps({'task_id': task.id}).encode())
            else:
                self.send_response(404)
                self.end_headers()
                self.wfile.write(json.dumps({"error": "Episode not found"}).encode())

def run(server_class=HTTPServer, handler_class=FilmVaultHandler, port=8000):
    server_address = ('', port)
    httpd = server_class(server_address, handler_class)
    print(f"Starting server on port {port}...")
    httpd.serve_forever()

if __name__ == '__main__':
    run() 