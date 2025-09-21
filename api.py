import requests
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Literal
import pandas as pd
import time
import os

base_url='https://api.github.com/search/repositories'

repo_minimum_size_kb=100
repo_updated_after_date='2025-01-01'
repo_minimum_stars=10000
max_per_page=100

#setting up parameter validations and default values
class Config(BaseModel):
    owner_type: Literal['public', 'private'] = 'public' #default = public repos
    # org: bool = True #default = organization owner repos
    archived: bool = False #default = unarchived repos
    fork: bool = False #default = exclude forks
    mirror: bool = False #default = exclude mirrors
    size: int = Field(repo_minimum_size_kb, ge=1) #repo size>0, default size is set in 'repo_minimum_size_kb'
    stars: int = Field(repo_minimum_stars, ge=1)  
    pushed: str = repo_updated_after_date #date of last update for this repo was from this specified date (default is set in 'repo_updated_after_date')
    language: str = 'python' #repo programming language, default = Python
    sort: Literal['updated','stars','forks','help-wanted-issues','best-match'] = 'updated' #valid sort-by params
    order: Literal['desc','asc'] = 'desc' #sort-by order
    per_page: int = Field(max_per_page, ge=1) #max results per page
    page: int = 1
    

#validation for push date parameter
def date_validator(vdate):
    try:
        datetime.strptime(vdate, "%Y-%m-%d")
    except ValueError:
        raise ValueError('pushed must be in format YYYY-MM-DD')
    return vdate

#build full request url:
def request_builder(cfg: Config):
    queries = f'?q=is:{cfg.owner_type}+stars:>{cfg.stars}+archived:{cfg.archived}+fork:{cfg.fork}+mirror:{cfg.mirror}+size:>{cfg.size}+pushed:>{cfg.pushed}+language:{cfg.language}'
    sort_order_paging = f'&sort={cfg.sort}&order={cfg.order}&per_page={cfg.per_page}&page={cfg.page}'
    return base_url+queries+sort_order_paging

#define retries in case of errors in the API get request
def fetch_with_retry(url, max_retries=3, backoff_factor=2):
    delay = 1
    for attempt in range(max_retries):
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.Timeout as e:
            print(f"Timeout error on attempt {attempt+1}: {e}")
        except requests.exceptions.ConnectionError as e:
            print(f"Connection error on attempt {attempt+1}: {e}")
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code
            print(f"HTTP error {status_code} on attempt {attempt+1}: {e}")
            if 400 <= status_code < 500 and status_code != 429:
                raise
        except requests.exceptions.RequestException as e:
            print(f"Generic requests error on attempt {attempt+1}: {e}")
        except Exception as e:
            print(f"Unexpected error on attempt {attempt+1}: {e}")
            raise
        if attempt + 1 == max_retries:
            raise
        time.sleep(delay)
        delay *= backoff_factor

#Final API request with pagination:
def extract_all(cfg: Config = Config()):
    unique_items = {}
    max_pages = 10
    current_page = 1
    total_count = None

    while current_page <= max_pages:
        cfg.page = current_page
        url = request_builder(cfg)
        print(f"Fetching page {current_page}: {url}")
        data = fetch_with_retry(url)
        if total_count is None:
            total_count = data.get('total_count', 0)
            if total_count == 0:
                print("No results found.")
                break
        items = data.get('items', [])
        
        #dedupe:
        for item in items:
            repo_id = item['id']
            unique_items[repo_id] = item

        if len(items) < cfg.per_page:
            break

        if len(unique_items) >= total_count:
            break

        current_page += 1

    all_unique = list(unique_items.values())
    print(f"Fetched {len(all_unique)} results out of {total_count}")

    return all_unique

df=pd.DataFrame(extract_all()) #fetch all

keep_cols = ['id','name','full_name','description','created_at','updated_at','pushed_at','size','stargazers_count','language','archived','disabled','topics']
df=df[keep_cols] #keep selected columns

#change list in 'topics' to string
df['topics'] = df['topics'].apply(lambda x: ','.join(x) if isinstance(x, list) else '')

#remove unwanted records
df = df[(df['disabled'] != True) & (df['archived'] != True)].reset_index()

#save raw to csv
path_to_project='C/Projects/Github_explore/'
path_to_data='C/Projects/Github_explore/'+'/data'
os.makedirs(path_to_data, exist_ok=True)
file_path = os.path.join(path_to_data, 'github_bronze.csv')

df.to_csv(file_path, index=False)
print(f'data saves to file {file_path}')