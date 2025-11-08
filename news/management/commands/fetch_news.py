# news/management/commands/fetch_news.py

# import requests
# from django.core.management.base import BaseCommand
# from news.models import Article, Category, Source
# from django.utils.dateparse import parse_datetime

# API_KEY = "193f6b232fc343ba8b2c02b696f2b85a" 






# class Command(BaseCommand):
#     help = 'Fetch latest news articles and save/update in DB'

#     def handle(self, *args, **options):
#         url = 'https://newsapi.org/v2/top-headlines'
#         params = {
#             'country': 'us',
#             'apiKey': API_KEY,
#             'pageSize': 20,
#         }
#         response = requests.get(url, params=params)
#         if response.status_code != 200:
#             self.stderr.write('Failed to fetch news')
#             return
        
#         data = response.json()
#         for item in data.get('articles', []):
#             # Category - for simplicity use 'General' or extend API call to get category if possible
#             category, created = Category.objects.get_or_create(name='General', slug='general')
            
#             # Source
#             source_data = item.get('source')
#             source, created = Source.objects.get_or_create(
#                 name=source_data.get('name') if source_data else "Unknown",
#                 defaults={'url': ''}  # no url from API source data
#             )

#             # Parse published_at string to datetime
#             published_at = parse_datetime(item.get('publishedAt')) or None

#             # Create or update article by unique url
#             article, created = Article.objects.update_or_create(
#                 url=item.get('url'),
#                 defaults={
#                     'title': item.get('title') or '',
#                     'description': item.get('description') or '',
#                     'content': item.get('content') or '',
#                     'published_at': published_at,
#                     'category': category,
#                     'source': source,
#                     'author': item.get('author'),
#                     'image_url': item.get('urlToImage')
#                 }
#             )
#             if created:
#                 self.stdout.write(f"Added article: {article.title}")
#             else:
#                 self.stdout.write(f"Updated article: {article.title}")

import time
import requests
from django.core.management.base import BaseCommand
from news.models import Article, Category, Source
from django.utils.dateparse import parse_datetime
from django.utils import timezone
import logging
logger = logging.getLogger(__name__)

# API_KEY = "193f6b232fc343ba8b2c02b696f2b85a"

# --- IMPORTANT: PASTE YOUR GUARDIAN API KEY HERE ---
GUARDIAN_API_KEY = "90942f4f-113f-4bda-91ea-5c1768314ad2" 



GEMINI_API_KEY = "AIzaSyDtKwvI9bGEBCSuI-hk6AdaMvr4WOVnOE0"
GEMINI_API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-preview-05-20:generateContent?key={GEMINI_API_KEY}"


def generate_ai_summary(article_content):
    """
    Calls the Gemini API to generate a summary for the given article content.
    """
    if not article_content:
        return None

    # We remove HTML tags for a cleaner summary
    from django.utils.html import strip_tags
    plain_text_content = strip_tags(article_content)
    
    # If the content is too short, no need to summarize
    if len(plain_text_content) < 250:
        return plain_text_content

    prompt = f"Summarize the following news article in two concise sentences:\n\n---\n\n{plain_text_content}"

    payload = {
        "contents": [{
            "parts": [{
                "text": prompt
            }]
        }]
    }

    try:
        response = requests.post(GEMINI_API_URL, json=payload)
        response.raise_for_status()
        data = response.json()
        summary = data['candidates'][0]['content']['parts'][0]['text']
        return summary.strip()
    except requests.exceptions.RequestException as e:
        print(f"Error calling Gemini API: {e}")
        return None
    except (KeyError, IndexError):
        print("Error parsing Gemini API response.")
        return None

class Command(BaseCommand):
    help = 'Fetches news from The Guardian API and generates AI summaries.'

    def handle(self, *args, **options):
        self.stdout.write("Starting to fetch and summarize news from The Guardian...")
        
        sections_to_fetch = {
            'world': 'general', 'business': 'business', 'technology': 'technology',
            'sport': 'sports', 'science': 'science', 'society': 'health', 'film': 'entertainment',
        }

        for section, category_slug in sections_to_fetch.items():
            self.stdout.write(f"--- Fetching articles for section: {section} ---")
            api_url = 'https://content.guardianapis.com/search'
            params = {
                'api-key': GUARDIAN_API_KEY, 'section': section,
                'show-fields': 'trailText,bodyText,thumbnail,byline', 'page-size': 5, # Fetch 5 per section to avoid hitting API limits quickly
            }

            try:
                response = requests.get(api_url, params=params)
                response.raise_for_status()
                articles_data = response.json().get('response', {}).get('results', [])
                
                category, _ = Category.objects.get_or_create(slug=category_slug, defaults={'name': category_slug.capitalize()})
                source, _ = Source.objects.get_or_create(name="The Guardian", defaults={'url': 'https://www.theguardian.com'})

                for item in articles_data:
                    article_defaults = {
                        'title': item.get('webTitle', ''),
                        'description': item.get('fields', {}).get('trailText', ''),
                        'content': item.get('fields', {}).get('bodyText', ''),
                        'published_at': parse_datetime(item.get('webPublicationDate')),
                        'category': category, 'source': source,
                        'author': item.get('fields', {}).get('byline'),
                        'image_url': item.get('fields', {}).get('thumbnail'),
                    }

                    article, created = Article.objects.update_or_create(
                        url=item.get('webUrl'), defaults=article_defaults
                    )
                    
                    # --- AI SUMMARIZATION STEP ---
                    # Only generate a summary if the article is new and has no summary yet.
                    if created or not article.ai_summary:
                        self.stdout.write(f"  > Generating AI summary for: {article.title}")
                        # Use the full content if available, otherwise use the description
                        content_to_summarize = article.content or article.description
                        summary = generate_ai_summary(content_to_summarize)
                        if summary:
                            article.ai_summary = summary
                            article.save()
                            self.stdout.write(self.style.SUCCESS("    >> Summary generated and saved!"))
                        else:
                            self.stdout.write(self.style.WARNING("    >> Failed to generate summary."))
                        
                        time.sleep(1) # Add a small delay to respect API rate limits
                    else:
                        self.stdout.write(f"  > Article already exists with summary: {article.title}")

            except requests.exceptions.RequestException as e:
                self.stderr.write(self.style.ERROR(f"API request failed for section {section}: {e}"))
        
        self.stdout.write(self.style.SUCCESS("\nNews fetch and summarization complete!"))


# class Command(BaseCommand):
#     help = 'Fetches news from The Guardian API and saves it to the database.'

#     def handle(self, *args, **options):
#         self.stdout.write("Starting to fetch news from The Guardian...")

#         # A mapping of Guardian sections to your project's category slugs
#         sections_to_fetch = {
#             'world': 'general',
#             'business': 'business',
#             'technology': 'technology',
#             'sport': 'sports',
#             'science': 'science',
#             'society': 'health', # Guardian's 'society' often covers health topics
#             'film': 'entertainment',
#         }

#         for section, category_slug in sections_to_fetch.items():
#             self.stdout.write(f"--- Fetching articles for section: {section} ---")
            
#             # --- Prepare the API request ---
#             api_url = 'https://content.guardianapis.com/search'
#             params = {
#                 'api-key': GUARDIAN_API_KEY,
#                 'section': section,
#                 'show-fields': 'trailText,bodyText,thumbnail,byline', # Request extra fields we need
#                 'page-size': 20, # Number of articles to fetch per section
#             }

#             try:
#                 response = requests.get(api_url, params=params)
#                 response.raise_for_status() # Raises an error for bad responses (4xx or 5xx)
#                 data = response.json().get('response', {})
#                 articles = data.get('results', [])

#                 if not articles:
#                     self.stdout.write(self.style.WARNING(f"No articles found for section: {section}"))
#                     continue

#                 # --- Get or create the Category for these articles ---
#                 category, created = Category.objects.get_or_create(
#                     slug=category_slug,
#                     defaults={'name': category_slug.capitalize()}
#                 )

#                 # --- Process each article from the API response ---
#                 for item in articles:
#                     # The Guardian API doesn't provide a separate source name, 
#                     # so we will use "The Guardian" as the source.
#                     source, _ = Source.objects.get_or_create(
#                         name="The Guardian",
#                         defaults={'url': 'https://www.theguardian.com'}
#                     )
                    
#                     # Ensure published_at is a valid datetime object
#                     published_at = parse_datetime(item.get('webPublicationDate'))

#                     # Use update_or_create to avoid duplicate articles
#                     article, created = Article.objects.update_or_create(
#                         url=item.get('webUrl'), # Use webUrl as the unique identifier
#                         defaults={
#                             'title': item.get('webTitle', ''),
#                             'description': item.get('fields', {}).get('trailText', ''),
#                             'content': item.get('fields', {}).get('bodyText', ''),
#                             'published_at': published_at,
#                             'category': category,
#                             'source': source,
#                             'author': item.get('fields', {}).get('byline'),
#                             'image_url': item.get('fields', {}).get('thumbnail'),
#                         }
#                     )
                    
#                     if created:
#                         self.stdout.write(self.style.SUCCESS(f"  > Added article: {article.title}"))
#                     else:
#                         self.stdout.write(f"  > Updated article: {article.title}")

#             except requests.exceptions.RequestException as e:
#                 self.stderr.write(self.style.ERROR(f"API request failed for section {section}: {e}"))
        
#         self.stdout.write(self.style.SUCCESS("\nNews fetch complete!"))


# CATEGORIES = [
#     ("general", "General"),
#     ("business", "Business"),
#     ("entertainment", "Entertainment"),
#     ("health", "Health"),
#     ("science", "Science"),
#     ("sports", "Sports"),
#     ("technology", "Technology")
# ]

# class Command(BaseCommand):
#     help = 'Fetch latest news articles by category and save/update in DB'

#     def handle(self, *args, **options):
#         logger.info("Starting news fetch...")
#         print("=== FETCHING NEWS AT TIME:", timezone.now())
#         for api_cat, cat_name in CATEGORIES:
#             url = 'https://newsapi.org/v2/top-headlines'
#             params = {
#                 'country': 'us',
#                 'apiKey': API_KEY,
#                 'category': api_cat,
#                 'pageSize': 20,
#             }
#             response = requests.get(url, params=params)
#             if response.status_code != 200:
#                 self.stderr.write(f'Failed to fetch news for category {cat_name}')
#                 continue

#             data = response.json()
#             category, created = Category.objects.get_or_create(name=cat_name, slug=api_cat)
#             for item in data.get('articles', []):
#                 source_data = item.get('source')
#                 source, created = Source.objects.get_or_create(
#                     name=source_data.get('name') if source_data else "Unknown",
#                     defaults={'url': ''}
#                 )
#                 published_at = parse_datetime(item.get('publishedAt')) or None
#                 article, created = Article.objects.update_or_create(
#                     url=item.get('url'),
#                     defaults={
#                         'title': item.get('title') or '',
#                         'description': item.get('description') or '',
#                         'content': item.get('content') or item.get('description') or '',
#                         'published_at': published_at,
#                         'category': category,
#                         'source': source,
#                         'author': item.get('author'),
#                         'image_url': item.get('urlToImage')
#                     }
#                 )
#                 msg = f"Added" if created else "Updated"
#                 self.stdout.write(f"{msg} article: {article.title} in {cat_name}")
#         logger.info("News fetch complete.")
#         print("=== COMPLETED NEWS FETCH AT:", timezone.now())
