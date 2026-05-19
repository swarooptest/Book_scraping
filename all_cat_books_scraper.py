import requests
import json
import csv
import time
import logging
from datetime import datetime
import pandas as pd
import os


class JustBooksCompleteScraper:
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
            'Connection': 'keep-alive'
        })

        # Set up logging
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('justbooks_scraping.log'),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)

        self.all_books = []

    def get_api_data(self, endpoint, params=None, delay=1):
        """Make API request with error handling and rate limiting"""
        try:
            time.sleep(delay)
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

    def parse_book_item(self, item):
        """Parse individual book item from JustBooks API response"""
        try:
            book = {
                'timestamp': datetime.now().isoformat(),
                'source': 'justbooks_api'
            }

            # Extract basic book information
            jb_info = item.get('jb_info', {})
            book['title'] = jb_info.get('title', '')
            book['author'] = self.extract_author(jb_info.get('author'))
            book['book_id'] = jb_info.get('titleid')

            # Extract rating and description
            book['rating'] = item.get('rating', 0)
            book['description'] = item.get('description', '')
            book['language'] = item.get('language', '')

            # Extract category information
            category_info = jb_info.get('category', {})
            if category_info:
                book['category_id'] = category_info.get('id')
                book['category_name'] = category_info.get('name')

            # Extract stock and rental information
            book['stock'] = jb_info.get('stock', 0)
            book['times_rented'] = jb_info.get('times_rented', 0)
            book['avg_reading_time'] = jb_info.get('avg_reading_time', '0')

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

            return book if book['title'] else None

        except Exception as e:
            self.logger.error(f"Error parsing book item: {e}")
            return None

    def extract_books_from_response(self, data):
        """Extract book information from API response"""
        books = []

        if isinstance(data, dict) and data.get('status') and 'successObject' in data:
            items = data['successObject']

            for item in items:
                if isinstance(item, dict):
                    book = self.parse_book_item(item)
                    if book:
                        books.append(book)

        return books

    def has_more_pages(self, data):
        """Check if there are more pages to fetch"""
        if isinstance(data, dict):
            return data.get('nextPageIsAvailable', False)
        return False

    def get_category_books(self, category_id, max_pages=50):
        """Scrape books from a specific category with pagination"""
        books = []
        page = 1

        self.logger.info(f"Starting to scrape category {category_id}")

        while page <= max_pages:
            params = {
                'page': page,
                'categories': category_id
            }

            data = self.get_api_data('getCategorywise', params)

            if not data or not data.get('status'):
                self.logger.warning(f"No valid data for category {category_id}, page {page}")
                break

            page_books = self.extract_books_from_response(data)

            if not page_books:
                self.logger.info(f"No more books found for category {category_id} at page {page}")
                break

            books.extend(page_books)
            self.logger.info(f"Found {len(page_books)} books on page {page} of category {category_id}")

            # Check if there are more pages
            if not self.has_more_pages(data):
                self.logger.info(f"No more pages available for category {category_id}")
                break

            page += 1

        self.logger.info(f"Total books found for category {category_id}: {len(books)}")
        return books

    def discover_all_categories(self, max_category_id=50, start_id=1):
        """Discover all available categories"""
        available_categories = {}

        self.logger.info(f"Discovering categories from {start_id} to {max_category_id}...")

        for category_id in range(start_id, max_category_id + 1):
            try:
                data = self.get_api_data('getCategorywise', {'page': 1, 'categories': category_id})

                if data and data.get('status') and data.get('successObject'):
                    books = self.extract_books_from_response(data)
                    if books:
                        category_name = books[0].get('category_name', f'Category {category_id}')
                        available_categories[category_id] = {
                            'name': category_name,
                            'sample_books_count': len(books),
                            'next_page_available': data.get('nextPageIsAvailable', False)
                        }
                        self.logger.info(f"Found category {category_id}: {category_name}")

                time.sleep(0.5)  # Rate limiting

            except Exception as e:
                self.logger.error(f"Error testing category {category_id}: {e}")
                continue

        self.logger.info(f"Discovery complete. Found {len(available_categories)} categories.")
        return available_categories

    def scrape_all_categories(self, max_category_id=50, max_pages_per_category=50, start_id=1):
        """Discover and scrape all available categories"""

        # Create output directory
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_dir = f"justbooks_complete_scraping_{timestamp}"
        os.makedirs(output_dir, exist_ok=True)

        self.logger.info(f"Output directory created: {output_dir}")

        # Phase 1: Discover all categories
        self.logger.info("=== PHASE 1: DISCOVERING ALL CATEGORIES ===")
        available_categories = self.discover_all_categories(max_category_id, start_id)

        if not available_categories:
            self.logger.warning("No categories found!")
            return []

        # Save categories summary
        categories_file = os.path.join(output_dir, "discovered_categories.json")
        with open(categories_file, 'w', encoding='utf-8') as f:
            json.dump({
                "discovery_timestamp": datetime.now().isoformat(),
                "total_categories": len(available_categories),
                "categories": available_categories
            }, f, indent=2, ensure_ascii=False)

        self.logger.info(f"Categories summary saved to: {categories_file}")

        # Phase 2: Scrape all discovered categories
        self.logger.info("=== PHASE 2: SCRAPING ALL CATEGORIES ===")
        self.logger.info(f"Will scrape {len(available_categories)} categories:")
        for cat_id, cat_info in available_categories.items():
            self.logger.info(f"  Category {cat_id}: {cat_info['name']}")

        all_books = []
        category_stats = {}

        for i, (category_id, category_info) in enumerate(available_categories.items(), 1):
            self.logger.info(f"Scraping {i}/{len(available_categories)}: {category_info['name']} (ID: {category_id})")

            try:
                category_books = self.get_category_books(category_id, max_pages_per_category)

                if category_books:
                    all_books.extend(category_books)
                    category_stats[category_info['name']] = len(category_books)
                    self.logger.info(f"  → Scraped {len(category_books)} books")

                    # Save individual category data
                    cat_filename = f"category_{category_id}_{category_info['name'].replace(' ', '_').replace('/', '_')}.csv"
                    cat_filepath = os.path.join(output_dir, cat_filename)
                    self.save_to_csv(category_books, cat_filepath)
                else:
                    self.logger.info(f"  → No books found")

                # Delay between categories
                time.sleep(2)

            except Exception as e:
                self.logger.error(f"Error scraping category {category_id}: {e}")
                continue

        # Phase 3: Save complete dataset
        self.logger.info("=== PHASE 3: SAVING COMPLETE DATASET ===")

        if all_books:
            # Save complete dataset
            complete_csv = os.path.join(output_dir, "ALL_JUSTBOOKS_COMPLETE_CATALOG.csv")
            complete_json = os.path.join(output_dir, "ALL_JUSTBOOKS_COMPLETE_CATALOG.json")

            self.save_to_csv(all_books, complete_csv)
            self.save_to_json(all_books, complete_json)

            # Generate comprehensive statistics
            self.generate_statistics_report(all_books, category_stats, output_dir)

            self.logger.info(f"SCRAPING COMPLETE!")
            self.logger.info(f"Total books scraped: {len(all_books)}")
            self.logger.info(f"Total categories scraped: {len(category_stats)}")
            self.logger.info(f"All data saved in: {output_dir}")

            # Print summary
            print(f"\n{'=' * 60}")
            print(f"SCRAPING SUMMARY")
            print(f"{'=' * 60}")
            print(f"Total Books: {len(all_books):,}")
            print(f"Total Categories: {len(category_stats)}")
            print(f"Output Directory: {output_dir}")
            print(f"\nBooks per Category:")
            for cat, count in sorted(category_stats.items(), key=lambda x: x[1], reverse=True):
                print(f"  {cat}: {count:,} books")

        return all_books

    def save_to_csv(self, books, filename):
        """Save books data to CSV"""
        if not books:
            return

        # Clean books data for CSV
        clean_books = []
        for book in books:
            clean_book = {k: v for k, v in book.items() if k != 'city_stock'}
            if 'city_stock' in book and book['city_stock']:
                clean_book['city_stock_info'] = str(book['city_stock'])
            clean_books.append(clean_book)

        df = pd.DataFrame(clean_books)
        df.to_csv(filename, index=False, encoding='utf-8')
        self.logger.info(f"Saved {len(books)} books to {filename}")

    def save_to_json(self, books, filename):
        """Save books data to JSON"""
        if not books:
            return

        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(books, f, indent=2, ensure_ascii=False, default=str)

        self.logger.info(f"Saved {len(books)} books to {filename}")

    def generate_statistics_report(self, books, category_stats, output_dir):
        """Generate comprehensive statistics report"""
        stats = {
            "scraping_completed": datetime.now().isoformat(),
            "total_books": len(books),
            "total_categories": len(category_stats),
            "category_breakdown": category_stats,
            "language_breakdown": {},
            "top_authors": {},
            "rating_stats": {},
            "rental_stats": {},
            "most_popular_books": []
        }

        # Language breakdown
        for book in books:
            lang = book.get('language', 'Unknown')
            stats['language_breakdown'][lang] = stats['language_breakdown'].get(lang, 0) + 1

        # Author breakdown (top 20)
        author_counts = {}
        for book in books:
            author = book.get('author', 'Unknown')
            if author and author != 'Unknown':
                author_counts[author] = author_counts.get(author, 0) + 1

        stats['top_authors'] = dict(sorted(author_counts.items(), key=lambda x: x[1], reverse=True)[:20])

        # Rating statistics
        ratings = [book.get('rating', 0) for book in books if book.get('rating', 0) > 0]
        if ratings:
            stats['rating_stats'] = {
                'average_rating': sum(ratings) / len(ratings),
                'total_rated_books': len(ratings),
                'highest_rated_count': len([r for r in ratings if r >= 4.5])
            }

        # Rental statistics
        total_rentals = sum(book.get('times_rented', 0) for book in books)
        stats['rental_stats'] = {
            'total_rentals': total_rentals,
            'average_rentals_per_book': total_rentals / len(books) if books else 0
        }

        # Most popular books (top 20 by rentals)
        stats['most_popular_books'] = sorted(
            [{'title': book.get('title'), 'author': book.get('author'),
              'times_rented': book.get('times_rented', 0), 'category': book.get('category_name')}
             for book in books],
            key=lambda x: x['times_rented'], reverse=True
        )[:20]

        # Save statistics
        stats_file = os.path.join(output_dir, "SCRAPING_STATISTICS_REPORT.json")
        with open(stats_file, 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2, ensure_ascii=False, default=str)

        self.logger.info(f"Statistics report saved to: {stats_file}")


def main():
    """Main function to run the complete scraper"""
    print("=" * 60)
    print("JUSTBOOKS COMPLETE CATALOG SCRAPER")
    print("=" * 60)

    # Updated configuration based on the full category list provided
    MAX_CATEGORY_ID = 100  # Increased to capture all categories
    MAX_PAGES_PER_CATEGORY = 100  # Increased to ensure we get everything
    START_CATEGORY_ID = 1

    print(f"Configuration:")
    print(f"  Category range: {START_CATEGORY_ID} to {MAX_CATEGORY_ID}")
    print(f"  Max pages per category: {MAX_PAGES_PER_CATEGORY}")
    print(f"  Expected categories: 40+ (Auto-Biography, Business, Classics, Comics, etc.)")
    print(f"  This will discover and scrape ALL categories automatically")

    # Ask for confirmation
    response = input(f"\nProceed with scraping? This may take several hours. (y/n): ").lower().strip()
    if response != 'y':
        print("Scraping cancelled.")
        return

    # Initialize scraper
    scraper = JustBooksCompleteScraper()

    start_time = time.time()

    try:
        # Run complete scraping with wider range
        all_books = scraper.scrape_all_categories(
            max_category_id=MAX_CATEGORY_ID,
            max_pages_per_category=MAX_PAGES_PER_CATEGORY,
            start_id=START_CATEGORY_ID
        )

        if all_books:
            print(f"\n🎉 SUCCESS! Scraped {len(all_books):,} books from JustBooks!")
            print(f"📊 Expected categories based on your list:")
            expected_categories = [
                "Auto-Biography", "Arts And Crafts", "Bengali", "Books About India",
                "Business And Management", "Business And Marketing", "Classics", "Comics",
                "Cookery", "General", "Geo-Politics", "Gujarati", "Health And Fitness",
                "Hindi", "History", "Humor", "Indian Writing", "Kannada", "Kids",
                "Knowledge", "Malayalam", "Marathi", "Medical", "Music & Movies",
                "Mystery And Thrillers", "Parenting And Child Care", "Popular Science",
                "Pre-Teens", "Psychology", "R&D", "Reference", "Romance", "Science",
                "Selfhelp", "Spirituality", "Sports", "Tamil", "Technical", "Teens",
                "Telugu", "Toddlers", "Trade, Investment, Finance", "Travel", "Urdu"
            ]
            print(f"📋 Total expected: ~{len(expected_categories)} categories")
        else:
            print(f"\n⚠️  No books were scraped.")

    except KeyboardInterrupt:
        print(f"\n\n⏹️  Scraping interrupted by user!")
    except Exception as e:
        print(f"\n❌ Error during scraping: {e}")
    finally:
        end_time = time.time()
        duration = end_time - start_time
        print(f"\n⏱️  Total scraping time: {duration:.1f} seconds ({duration / 60:.1f} minutes)")
        print(f"📁 Check the timestamped output directory for all results!")


if __name__ == "__main__":
    main()