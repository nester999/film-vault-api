import re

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

def extract_movies(text):
    if not text:
        return []

    movie_pattern = r'\b([A-Z][\w\s\':,-]+?)(?:\s\((\d{4})\))?\b'
    matches = re.finditer(movie_pattern, text)

    references = []
    for match in matches:
        title = match.group(1).strip()
        year = int(match.group(2)) if match.group(2) else None

        # Filter out common non-movie phrases
        if title.lower() in ['top', 'the film vault', 'tfv patreon', 'loaded for bear', 'attys antiques', 'baldywood newsletter', 'comedy confessional']:
            continue

        context = text[max(0, match.start() - 50):min(len(text), match.end() + 50)]

        references.append(MovieReference(
            title=title,
            year=year,
            context=context
        ))

    return references
