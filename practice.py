import requests
from bs4 import BeautifulSoup

# Step 1: Fetch HTML Content
url = "https://www.allrecipes.com/recipe/282836/buffalo-chicken-baked-ziti/"  # Replace with the target URL
response = requests.get(url)
html_content = response.text

# Step 2: Parse HTML
soup = BeautifulSoup(html_content, 'html.parser')

# Step 3: Extract Specific Data (example: all paragraph texts)
paragraphs = soup.find_all('p')
for p in paragraphs:
    print(p.get_text())

# You can also extract specific elements by ID, class, or other attributes
# title = soup.find('h1', class_='main-title').get_text()
#print(title)