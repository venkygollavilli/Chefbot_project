import requests
from bs4 import BeautifulSoup
import time
import json
from datetime import datetime
from typing import List, Dict
import logging

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('scraper.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Headers to mimic a browser request
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Accept-Encoding": "gzip, deflate, br",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1"
}


def get_recipe_urls_from_category(category_url: str, max_recipes: int = 25) -> List[str]:
    """
    Scrape a category page to extract recipe URLs.
    
    Args:
        category_url: URL of the category page
        max_recipes: Maximum number of recipe URLs to extract (default: 25)
    
    Returns:
        List of recipe URLs
    """
    logger.info(f"Fetching recipe URLs from category page: {category_url}")
    
    try:
        response = requests.get(category_url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        
        recipe_urls = []
        
        # Try multiple selectors to find recipe links
        # Allrecipes uses various link patterns
        selectors = [
            'a[href*="/recipe/"]',  # General recipe links
            'a.card__titleLink',     # Card title links
            'a.comp.mntl-card-list-items__link',  # Card list items
            'a[data-testid="mntl-card-list-items"]',  # Test ID selector
        ]
        
        for selector in selectors:
            links = soup.select(selector)
            for link in links:
                href = link.get('href', '')
                if href:
                    # Convert relative URLs to absolute
                    if href.startswith('/'):
                        href = 'https://www.allrecipes.com' + href
                    elif not href.startswith('http'):
                        continue
                    
                    # Check if it's a recipe URL
                    if '/recipe/' in href and href not in recipe_urls:
                        recipe_urls.append(href)
                        if len(recipe_urls) >= max_recipes:
                            break
            
            if len(recipe_urls) >= max_recipes:
                break
        
        # Fallback: find all links and filter
        if len(recipe_urls) < max_recipes:
            all_links = soup.find_all('a', href=True)
            for link in all_links:
                href = link.get('href', '')
                if href.startswith('/'):
                    href = 'https://www.allrecipes.com' + href
                
                if '/recipe/' in href and href.startswith('https://www.allrecipes.com/recipe/') and href not in recipe_urls:
                    recipe_urls.append(href)
                    if len(recipe_urls) >= max_recipes:
                        break
        
        logger.info(f"Found {len(recipe_urls)} recipe URLs")
        return recipe_urls[:max_recipes]
        
    except requests.RequestException as e:
        logger.error(f"Error fetching category page: {e}")
        return []
    except Exception as e:
        logger.error(f"Error parsing category page: {e}")
        return []


def scrape_recipe(recipe_url: str) -> Dict:
    """
    Scrape detailed information from a single recipe page.
    
    Args:
        recipe_url: URL of the recipe page
    
    Returns:
        Dictionary containing recipe data
    """
    logger.info(f"Scraping recipe: {recipe_url}")
    
    try:
        response = requests.get(recipe_url, headers=HEADERS, timeout=10)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        
        # Extract title
        title = "N/A"
        title_selectors = [
            'h1.headline.heading-content',
            'h1[data-testid="recipe-title"]',
            'h1.recipe-title',
            'h1'
        ]
        for selector in title_selectors:
            title_elem = soup.select_one(selector)
            if title_elem:
                title = title_elem.get_text(strip=True)
                break
        
        # Extract times (prep, cook, total)
        prep_time = ""
        cook_time = ""
        total_time = ""
        
        # Method 1: Look for text patterns like "Prep Time:\n15 mins"
        # The HTML structure shows labels and values are in separate text nodes
        all_text = soup.get_text('\n')  # Use newline as separator
        lines = [line.strip() for line in all_text.split('\n') if line.strip()]
        
        for i, line in enumerate(lines):
            line_lower = line.lower()
            
            # Look for "Prep Time:" and get the next line
            if line_lower == 'prep time:' and i + 1 < len(lines):
                prep_time = lines[i + 1]
            elif 'prep time:' in line_lower:
                # Handle "Prep Time: 15 mins" on same line
                prep_time = line.split(':', 1)[-1].strip()
            
            # Look for "Cook Time:" 
            if line_lower == 'cook time:' and i + 1 < len(lines):
                cook_time = lines[i + 1]
            elif 'cook time:' in line_lower and not cook_time:
                cook_time = line.split(':', 1)[-1].strip()
            
            # Look for "Total Time:"
            if line_lower == 'total time:' and i + 1 < len(lines):
                total_time = lines[i + 1]
            elif 'total time:' in line_lower and not total_time:
                total_time = line.split(':', 1)[-1].strip()
        
        # Method 2: Try specific selectors for recipe details
        if not prep_time or not cook_time or not total_time:
            time_selectors = [
                'div.mntl-recipe-details__item',
                'div.recipe-meta-item',
                'div[class*="recipe-details"]',
                'div[class*="time"]'
            ]
            
            for selector in time_selectors:
                meta_items = soup.select(selector)
                for item in meta_items:
                    full_text = item.get_text(' ', strip=True)
                    text_lower = full_text.lower()
                    
                    # Extract time values
                    if not prep_time and 'prep time' in text_lower:
                        # Try to extract just the time value
                        parts = full_text.split('Prep Time:', 1)
                        if len(parts) > 1:
                            prep_time = parts[1].strip()
                        else:
                            parts = full_text.split('prep time:', 1)
                            if len(parts) > 1:
                                prep_time = parts[1].strip()
                    
                    if not cook_time and 'cook time' in text_lower:
                        parts = full_text.split('Cook Time:', 1)
                        if len(parts) > 1:
                            cook_time = parts[1].strip()
                        else:
                            parts = full_text.split('cook time:', 1)
                            if len(parts) > 1:
                                cook_time = parts[1].strip()
                    
                    if not total_time and 'total time' in text_lower:
                        parts = full_text.split('Total Time:', 1)
                        if len(parts) > 1:
                            total_time = parts[1].strip()
                        else:
                            parts = full_text.split('total time:', 1)
                            if len(parts) > 1:
                                total_time = parts[1].strip()
        
        # Extract servings (using same pattern as times)
        servings = ""
        
        # Look for "Servings:" in the text
        for i, line in enumerate(lines):
            line_lower = line.lower()
            
            if line_lower == 'servings:' and i + 1 < len(lines):
                servings = lines[i + 1]
                break
            elif 'servings:' in line_lower:
                servings = line.split(':', 1)[-1].strip()
                if servings:
                    break
        
        # Fallback method
        if not servings:
            servings_selectors = [
                'div.mntl-recipe-details__item',
                'span.recipe-meta-item-body',
                'div.recipe-meta-item'
            ]
            for selector in servings_selectors:
                items = soup.select(selector)
                for item in items:
                    text = item.get_text(strip=True).lower()
                    if 'servings' in text or 'yield' in text:
                        full_text = item.get_text(strip=True)
                        if ':' in full_text:
                            servings = full_text.split(':', 1)[-1].strip()
                        else:
                            servings = full_text
                        if servings:
                            break
                if servings:
                    break
        
        # Extract ingredients (with quantities and measurements)
        ingredients = []
        
        # Method 1: Get full ingredient list items (includes quantity + name)
        ingredient_selectors = [
            'li.mntl-structured-ingredients__list-item',  # Full ingredient item with quantity
            'li[class*="ingredient"]',  # Generic ingredient list items
            'ul.mntl-structured-ingredients__list li',  # Structured ingredient list
            'li.ingredients-item',  # Fallback to old selector
        ]
        
        for selector in ingredient_selectors:
            ingredient_elements = soup.select(selector)
            if ingredient_elements:
                for elem in ingredient_elements:
                    # Get the full text of the list item (includes quantity + measurement + name)
                    ingredient_text = elem.get_text(' ', strip=True)
                    # Clean up any extra whitespace
                    ingredient_text = ' '.join(ingredient_text.split())
                    if ingredient_text and ingredient_text not in ingredients:
                        # Filter out non-ingredient text like "Add all ingredients to list"
                        if len(ingredient_text) > 3 and not ingredient_text.lower().startswith('add'):
                            ingredients.append(ingredient_text)
                if ingredients:
                    break
        
        # Fallback: If no ingredients found, try getting just ingredient names
        if not ingredients:
            name_selectors = ['span.ingredients-item-name', 'span[data-ingredient-name="true"]']
            for selector in name_selectors:
                ingredient_elements = soup.select(selector)
                if ingredient_elements:
                    for elem in ingredient_elements:
                        ingredient_text = elem.get_text(strip=True)
                        if ingredient_text and ingredient_text not in ingredients:
                            ingredients.append(ingredient_text)
                    if ingredients:
                        break
        
        # Extract instructions
        instructions = []
        instruction_selectors = [
            'li.subcontainer.instructions-section-item div.section-body',
            'li.instructions-section-item p',
            'div.paragraph p',
            'ol.recipe-instructions li',
            'div.recipe-instructions p',
            'li[class*="instruction"] p',
            'div[class*="instruction"] p',
            'ol li p',
            'ul.instructions li',
            'div.instructions li'
        ]
        
        for selector in instruction_selectors:
            instruction_elements = soup.select(selector)
            if instruction_elements:
                for elem in instruction_elements:
                    instruction_text = elem.get_text(strip=True)
                    # Filter out very short or empty instructions
                    if instruction_text and len(instruction_text) > 10 and instruction_text not in instructions:
                        instructions.append(instruction_text)
                if instructions:
                    break
        
        # Fallback: try to find any ordered list that might contain instructions
        if not instructions:
            ol_elements = soup.find_all('ol')
            for ol in ol_elements:
                li_elements = ol.find_all('li')
                if len(li_elements) >= 2:  # Likely instructions if it has multiple items
                    for li in li_elements:
                        text = li.get_text(strip=True)
                        if text and len(text) > 10:
                            instructions.append(text)
                    if instructions:
                        break
        
        # Extract description if available
        description = ""
        desc_selectors = [
            'div.recipe-summary',
            'p.recipe-summary',
            'div[data-testid="recipe-summary"]'
        ]
        for selector in desc_selectors:
            desc_elem = soup.select_one(selector)
            if desc_elem:
                description = desc_elem.get_text(strip=True)
                break
        
        # Extract rating if available
        rating = ""
        review_count = ""
        rating_selectors = [
            'span.review-star-text',
            'div.recipe-rating',
            'span[data-testid="rating"]'
        ]
        for selector in rating_selectors:
            rating_elem = soup.select_one(selector)
            if rating_elem:
                rating = rating_elem.get_text(strip=True)
                break
        
        recipe_data = {
            "url": recipe_url,
        "title": title,
            "description": description,
        "prep_time": prep_time,
        "cook_time": cook_time,
        "total_time": total_time,
            "servings": servings,
        "ingredients": ingredients,
            "instructions": instructions,
            "rating": rating,
            "review_count": review_count,
            "scraped_at": datetime.now().isoformat()
        }
        
        logger.info(f"Successfully scraped: {title}")
        return recipe_data
        
    except requests.RequestException as e:
        logger.error(f"Error fetching recipe page {recipe_url}: {e}")
        return {
            "url": recipe_url,
            "title": "Error",
            "description": "",
            "prep_time": "",
            "cook_time": "",
            "total_time": "",
            "servings": "",
            "ingredients": [],
            "instructions": [],
            "rating": "",
            "review_count": "",
            "error": str(e),
            "scraped_at": datetime.now().isoformat()
        }
    except Exception as e:
        logger.error(f"Error parsing recipe page {recipe_url}: {e}")
        return {
            "url": recipe_url,
            "title": "Error",
            "description": "",
            "prep_time": "",
            "cook_time": "",
            "total_time": "",
            "servings": "",
            "ingredients": [],
            "instructions": [],
            "rating": "",
            "review_count": "",
            "error": str(e),
            "scraped_at": datetime.now().isoformat()
        }


def scrape_category(category_url: str, max_recipes: int = 25, delay: float = 1.0) -> List[Dict]:
    """
    Main function to scrape a category page and all its recipes.
    
    Args:
        category_url: URL of the category page
        max_recipes: Maximum number of recipes to scrape (default: 25)
        delay: Delay between requests in seconds (default: 1.0)
    
    Returns:
        List of recipe dictionaries
    """
    logger.info(f"Starting to scrape category: {category_url}")
    
    # Step 1: Get recipe URLs from category page
    recipe_urls = get_recipe_urls_from_category(category_url, max_recipes)
    
    if not recipe_urls:
        logger.warning("No recipe URLs found on category page")
        return []
    
    # Step 2: Scrape each recipe page
    all_recipes = []
    for i, recipe_url in enumerate(recipe_urls, start=1):
        logger.info(f"Scraping recipe {i}/{len(recipe_urls)}: {recipe_url}")
        recipe_data = scrape_recipe(recipe_url)
        all_recipes.append(recipe_data)
        
        # Be respectful - add delay between requests
        if i < len(recipe_urls):
            time.sleep(delay)
    
    logger.info(f"Successfully scraped {len(all_recipes)} recipes")
    return all_recipes


def save_recipes_to_json(recipes: List[Dict], filename: str = "scraped_recipes.json"):
    """
    Save scraped recipes to a JSON file.
    
    Args:
        recipes: List of recipe dictionaries
        filename: Output filename
    """
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(recipes, f, indent=2, ensure_ascii=False)
    logger.info(f"Saved {len(recipes)} recipes to {filename}")


if __name__ == "__main__":
    # Example category URLs from Allrecipes
    # You can change this to any category page
    category_urls = [
        "https://www.allrecipes.com/recipes/76/appetizers-and-snacks/",
        "https://www.allrecipes.com/recipes/17561/lunch/",
        "https://www.allrecipes.com/recipes/78/breakfast-and-brunch/",
        "https://www.allrecipes.com/recipes/79/desserts/",
    ]
    
    # Use the first category as default
    category_url = category_urls[0]
    
    # Scrape the category
    recipes = scrape_category(category_url, max_recipes=25, delay=1.0)
    
    # Save to JSON file
    if recipes:
        save_recipes_to_json(recipes, "scraped_recipes.json")
        
        # Print summary
        print(f"\n{'='*60}")
        print(f"Scraping Complete!")
        print(f"{'='*60}")
        print(f"Total recipes scraped: {len(recipes)}")
        print(f"\nSample recipe:")
        if recipes:
            sample = recipes[0]
            print(f"Title: {sample.get('title', 'N/A')}")
            print(f"URL: {sample.get('url', 'N/A')}")
            print(f"Ingredients: {len(sample.get('ingredients', []))} items")
            print(f"Instructions: {len(sample.get('instructions', []))} steps")
    else:
        print("No recipes were scraped. Please check the logs for errors.")
