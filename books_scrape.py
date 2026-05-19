import requests
import json
import csv
import time
import logging
from datetime import datetime
import pandas as pd


class JustBooksAPIScraper:
    def __init__(self):
        self.api_base_url = "https://esapi.justbooks.in"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Accept': 'application/json, text/plain, */*',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'Referer': 'https://justbooks.in/',
            'Origin': 'https://justbooks.in',
            'Connection': 'keep-alive',
            'Sec-Fetch-Dest': 'empty',
            'Sec-Fetch-Mode': 'cors',
            'Sec-Fetch-Site': 'same-site'
        })

        # Set up logging
        logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
        self.logger = logging.getLogger(__name__)

        self.all_books = []

    def get_api_data(self, endpoint, params=None, delay=1):
        """Make API request with error handling and rate limiting"""
        try:
            time.sleep(delay)  # Rate limiting
            url = f"{self.api_base_url}/{endpoint.lstrip('/')}"

            self.logger.info(f"Fetching: {url} with params: {params}")
            response = self.session.get(url, params=params)
            response.raise_for_status()

            return response.json()
        except requests.RequestException as e:
            self.logger.error(f"API request failed for {endpoint}: {e}")
            return None
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to decode JSON response: {e}")
            return None

    def get_category_books(self, category_id, max_pages=None):
        """Scrape books from a specific category with pagination"""
        books = []
        page = 1

        while True:
            self.logger.info(f"Fetching category {category_id}, page {page}")

            params = {
                'page': page,
                'categories': category_id
            }

            data = self.get_api_data('getCategorywise', params)

            if not data:
                self.logger.warning(f"No data received for category {category_id}, page {page}")
                break

            # Extract books from response (adjust based on actual JSON structure)
            page_books = self.extract_books_from_response(data)

            if not page_books:
                self.logger.info(f"No more books found for category {category_id}")
                break

            books.extend(page_books)
            self.logger.info(f"Found {len(page_books)} books on page {page}")

            # Check if we should continue
            if max_pages and page >= max_pages:
                break

            # Check if there are more pages (adjust based on API response structure)
            if not self.has_more_pages(data, page):
                break

            page += 1

        self.logger.info(f"Total books found for category {category_id}: {len(books)}")
        return books

    def extract_books_from_response(self, data):
        """Extract book information from API response"""
        books = []

        # Based on actual JustBooks API structure
        if isinstance(data, dict):
            if data.get('status') and 'successObject' in data:
                items = data['successObject']
            else:
                return books
        else:
            return books

        # Process each book item
        for item in items:
            if isinstance(item, dict):
                book = self.parse_book_item(item)
                if book:
                    books.append(book)

        return books

    def parse_book_item(self, item):
        """Parse individual book item from JustBooks API response"""
        try:
            book = {
                'timestamp': datetime.now().isoformat(),
                'source': 'justbooks_api'
            }

            # Extract basic book information
            book['title'] = item.get('jb_info', {}).get('title', '')
            book['author'] = self.extract_author(item.get('jb_info', {}).get('author'))
            book['book_id'] = item.get('jb_info', {}).get('titleid')

            # Extract rating and description
            book['rating'] = item.get('rating', 0)
            book['description'] = item.get('description', '')
            book['language'] = item.get('language', '')

            # Extract category information
            category_info = item.get('jb_info', {}).get('category', {})
            if category_info:
                book['category_id'] = category_info.get('id')
                book['category_name'] = category_info.get('name')

            # Extract stock and rental information
            book['stock'] = item.get('jb_info', {}).get('stock', 0)
            book['times_rented'] = item.get('jb_info', {}).get('times_rented', 0)
            book['avg_reading_time'] = item.get('jb_info', {}).get('avg_reading_time', '0')

            # Extract image URL
            book['image_url'] = item.get('image_url', '')

            # Extract availability information
            book['wishlist_available'] = item.get('wishlistAvailable', False)
            book['primus'] = item.get('primus', False)

            # Extract warehouse stock information
            city_stock = item.get('city_wh_stock', [])
            if city_stock:
                book['city_stock'] = {}
                for stock_item in city_stock:
                    if isinstance(stock_item, dict):
                        book['city_stock'].update(stock_item)

            # Ensure we have at least a title to consider this valid
            if not book['title']:
                return None

            return book

        except Exception as e:
            self.logger.error(f"Error parsing book item: {e}")
            return None

    def extract_author(self, author_data):
        """Extract author name from author data"""
        if not author_data:
            return "Unknown"

        if isinstance(author_data, dict):
            return author_data.get('name', 'Unknown')
        elif isinstance(author_data, str):
            return author_data
        else:
            return "Unknown"

    def has_more_pages(self, data, current_page):
        """Check if there are more pages to fetch based on JustBooks API response"""
        if isinstance(data, dict):
            # JustBooks API includes 'nextPageIsAvailable' field
            return data.get('nextPageIsAvailable', False)

        return False

    def discover_categories(self):
        """Try to discover available categories"""
        # Try different endpoints that might list categories
        potential_endpoints = [
            'getCategories',
            'categories',
            'getAllCategories',
            'category/list'
        ]

        for endpoint in potential_endpoints:
            data = self.get_api_data(endpoint)
            if data:
                self.logger.info(f"Found categories endpoint: {endpoint}")
                return data

        self.logger.warning("Could not find categories endpoint")
        return None

    def scrape_multiple_categories(self, category_ids, max_pages_per_category=5):
        """Scrape books from multiple categories"""
        all_books = []

        for category_id in category_ids:
            self.logger.info(f"Starting to scrape category {category_id}")
            category_books = self.get_category_books(category_id, max_pages_per_category)

            # Add category info to each book
            for book in category_books:
                book['scraped_category_id'] = category_id

            all_books.extend(category_books)

            # Brief pause between categories
            time.sleep(2)

        self.all_books = all_books
        return all_books

    def search_books(self, query, max_pages=3):
        """Search for books using the API"""
        books = []
        page = 1

        while page <= max_pages:
            params = {
                'page': page,
                'search': query  # Adjust parameter name as needed
            }

            # Try different search endpoints
            search_endpoints = ['search', 'searchBooks', 'getBooks']

            data = None
            for endpoint in search_endpoints:
                data = self.get_api_data(endpoint, params)
                if data:
                    break

            if not data:
                break

            page_books = self.extract_books_from_response(data)
            if not page_books:
                break

            books.extend(page_books)
            page += 1

        return books

    def save_to_csv(self, books=None, filename=None):
        """Save books data to CSV"""
        if books is None:
            books = self.all_books

        if not books:
            self.logger.warning("No books to save")
            return

        if filename is None:
            filename = f"justbooks_api_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

        # Remove raw_data for CSV (too complex)
        clean_books = []
        for book in books:
            clean_book = {k: v for k, v in book.items() if k != 'raw_data'}
            clean_books.append(clean_book)

        df = pd.DataFrame(clean_books)
        df.to_csv(filename, index=False, encoding='utf-8')

        self.logger.info(f"Saved {len(books)} books to {filename}")

    def save_to_json(self, books=None, filename=None):
        """Save books data to JSON"""
        if books is None:
            books = self.all_books

        if not books:
            self.logger.warning("No books to save")
            return

        if filename is None:
            filename = f"justbooks_api_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"

        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(books, f, indent=2, ensure_ascii=False, default=str)

        self.logger.info(f"Saved {len(books)} books to {filename}")

    def get_book_details(self, book_id):
        """Get detailed information for a specific book"""
        endpoints_to_try = [
            f'getBook/{book_id}',
            f'book/{book_id}',
            f'getBookDetails?id={book_id}'
        ]

        for endpoint in endpoints_to_try:
            data = self.get_api_data(endpoint)
            if data:
                return data

        return None


# Example usage and testing
if __name__ == "__main__":
    scraper = JustBooksAPIScraper()

    # Test the API with the category you found (15)
    print("Testing API scraper...")

    # Scrape category 15 (first few pages)
    books = scraper.get_category_books(15, max_pages=3)

    if books:
        print(f"\nFound {len(books)} books")
        print("\nSample book data:")
        for book in books[:2]:  # Show first 2 books
            print(f"Title: {book.get('title', 'N/A')}")
            print(f"Author: {book.get('author', 'N/A')}")
            print(f"Price: {book.get('price', 'N/A')}")
            print("-" * 50)

        # Save data
        scraper.save_to_csv(books)
        scraper.save_to_json(books)
    else:
        print("No books found. Check the API response structure.")

    # Try to discover other categories
    print("\nTrying to discover categories...")
    categories = scraper.discover_categories()
    if categories:
        print("Categories data:", json.dumps(categories, indent=2)[:500])