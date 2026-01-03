from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import mysql.connector
from mysql.connector import Error
import os
from typing import Optional
import logging

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Content Search API",
    description="Smart content matching API",
    version="1.0.0"
)

# CORS - Apni website ka domain add karna
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Production me apna domain dalo: ["https://yourwebsite.com"]
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database Configuration
def get_db_config():
    return {
        'host': os.getenv('DB_HOST', 'localhost'),
        'user': os.getenv('DB_USER', 'root'),
        'password': os.getenv('DB_PASSWORD', ''),
        'database': os.getenv('DB_NAME', 'your_db'),
        'port': int(os.getenv('DB_PORT', '3306'))
    }

# Database Connection Function
def get_db_connection():
    try:
        connection = mysql.connector.connect(**get_db_config())
        if connection.is_connected():
            logger.info("Database connected successfully")
            return connection
    except Error as e:
        logger.error(f"Database connection error: {e}")
        raise HTTPException(status_code=500, detail=f"Database connection failed: {str(e)}")

# Root endpoint - Check API status
@app.get("/")
def root():
    return {
        "status": "online",
        "message": "Content Search API is running!",
        "endpoints": {
            "search": "/search?query=your_search_term",
            "health": "/health"
        }
    }

# Health check
@app.get("/health")
def health_check():
    try:
        conn = get_db_connection()
        conn.close()
        return {"status": "healthy", "database": "connected"}
    except:
        return {"status": "unhealthy", "database": "disconnected"}

# Main Search Endpoint
@app.get("/search")
def search_content(
    query: str = Query(..., description="Search query", min_length=1),
    limit: int = Query(10, ge=1, le=50, description="Number of results"),
    category: Optional[str] = Query(None, description="Filter by category"),
    sort_by: str = Query("relevance", description="Sort by: relevance, date, views")
):
    """
    Smart content search with relevance ranking
    
    Parameters:
    - query: Search keywords
    - limit: Number of results (1-50)
    - category: Optional category filter
    - sort_by: Sort order (relevance/date/views)
    """
    
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        # Base SQL query with FULLTEXT search
        sql = """
            SELECT 
                id,
                title,
                description,
                content,
                page_url,
                category,
                views,
                created_at,
                MATCH(title, content, keywords) AGAINST(%s IN NATURAL LANGUAGE MODE) as relevance_score
            FROM pages
            WHERE MATCH(title, content, keywords) AGAINST(%s IN NATURAL LANGUAGE MODE)
        """
        
        params = [query, query]
        
        # Category filter
        if category:
            sql += " AND category = %s"
            params.append(category)
        
        # Sorting
        if sort_by == "date":
            sql += " ORDER BY created_at DESC"
        elif sort_by == "views":
            sql += " ORDER BY views DESC"
        else:  # relevance (default)
            sql += " ORDER BY relevance_score DESC"
        
        sql += " LIMIT %s"
        params.append(limit)
        
        # Execute query
        cursor.execute(sql, params)
        results = cursor.fetchall()
        
        # Close connections
        cursor.close()
        connection.close()
        
        logger.info(f"Search query: '{query}' - Found {len(results)} results")
        
        return {
            "success": True,
            "query": query,
            "count": len(results),
            "results": results
        }
        
    except Error as e:
        logger.error(f"Database error: {e}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")

# Get categories (for dropdown/filter)
@app.get("/categories")
def get_categories():
    try:
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        cursor.execute("SELECT DISTINCT category FROM pages ORDER BY category")
        categories = [row['category'] for row in cursor.fetchall()]
        
        cursor.close()
        connection.close()
        
        return {"success": True, "categories": categories}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Advanced search with multiple filters
@app.post("/advanced-search")
def advanced_search(search_params: dict):
    """
    Advanced search with user preferences
    
    Body example:
    {
        "query": "search term",
        "preferences": {
            "categories": ["tech", "news"],
            "min_views": 100,
            "date_from": "2024-01-01"
        }
    }
    """
    try:
        query = search_params.get('query', '')
        preferences = search_params.get('preferences', {})
        
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)
        
        sql = """
            SELECT 
                *,
                MATCH(title, content, keywords) AGAINST(%s IN NATURAL LANGUAGE MODE) as relevance
            FROM pages
            WHERE MATCH(title, content, keywords) AGAINST(%s IN NATURAL LANGUAGE MODE)
        """
        params = [query, query]
        
        # Apply preferences
        if preferences.get('categories'):
            placeholders = ', '.join(['%s'] * len(preferences['categories']))
            sql += f" AND category IN ({placeholders})"
            params.extend(preferences['categories'])
        
        if preferences.get('min_views'):
            sql += " AND views >= %s"
            params.append(preferences['min_views'])
        
        if preferences.get('date_from'):
            sql += " AND created_at >= %s"
            params.append(preferences['date_from'])
        
        sql += " ORDER BY relevance DESC LIMIT 20"
        
        cursor.execute(sql, params)
        results = cursor.fetchall()
        
        cursor.close()
        connection.close()
        
        return {"success": True, "results": results}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))