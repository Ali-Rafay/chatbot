#!/usr/bin/env python3
"""
Flask Web Application with AI Chatbot for Real Estate Database
"""

from flask import Flask, render_template, request, jsonify
import sqlite3
from query_helper import RealEstateQueryHelper
from chatbot_handler import RealEstateChatbot
import json
import os
import re

app = Flask(__name__)
app.config['DATABASE'] = 'database/real_estate.db'
app.config['COMPANY_POLICY'] = 'company_policy.json'

# Initialize chatbot (will be created per session in production)
chatbot_sessions = {}

def get_db():
    """Get database connection"""
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn

def get_or_create_chatbot(session_id: str) -> RealEstateChatbot:
    """Get or create chatbot for session"""
    if session_id not in chatbot_sessions:
        chatbot_sessions[session_id] = RealEstateChatbot(
            db_path=app.config['DATABASE'],
            company_policy_path=app.config['COMPANY_POLICY']
        )
    return chatbot_sessions[session_id]

@app.route('/')
def index():
    """Home page with chatbot interface"""
    return render_template('index.html')



@app.route('/api/chat', methods=['POST'])
def chat():
    try:
        data = request.json
        user_message = data.get('message', '').lower()

        if not user_message:
            return jsonify({'error': 'Message is required'}), 400

        # --- Extract Borough ---
        boroughs = ["brooklyn", "manhattan", "queens", "bronx", "staten island"]
        borough = None
        for b in boroughs:
            if b in user_message:
                borough = b
                break

        # --- Extract Bedrooms ---
        beds_match = re.search(r'(\d+)\s*bed', user_message)
        beds = int(beds_match.group(1)) if beds_match else 1

        # --- Extract Price Range ---
        price_match = re.search(r'(\d{3,6})\s*(?:to|-)\s*(\d{3,6})', user_message)
        if price_match:
            min_price = int(price_match.group(1))
            max_price = int(price_match.group(2))
        else:
            min_price = 0
            max_price = 999999999

        # If a borough was found → search DB
        if borough:
            conn = sqlite3.connect("database/real_estate.db")
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            query = """
                SELECT * FROM properties
                WHERE borough LIKE ?
                AND price BETWEEN ? AND ?
                AND beds >= ?
                LIMIT 5
            """

            cursor.execute(query, (f"%{borough.title()}%", min_price, max_price, beds))
            results = [dict(row) for row in cursor.fetchall()]
            conn.close()

            if results:
                return jsonify({
                    "type": "properties",
                    "results": results
                })
            else:
                return jsonify({
                    "type": "text",
                    "response": "No properties found matching your criteria. Try adjusting price or bedroom count."
                })

        # If no borough detected → normal chatbot
        chatbot = get_or_create_chatbot("default")
        response = chatbot.chat(user_message)

        return jsonify({
            "type": "text",
            "response": response
        })

    except Exception as e:
        print("ERROR:", e)
        return jsonify({'error': str(e)}), 500

@app.route('/api/chat/reset', methods=['POST'])
def reset_chat():
    """Reset chatbot conversation"""
    try:
        data = request.json
        session_id = data.get('session_id', 'default')
        
        if session_id in chatbot_sessions:
            chatbot_sessions[session_id].reset_conversation()
        
        return jsonify({'message': 'Conversation reset successfully'})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/policy', methods=['GET'])
def get_policy():
    """Get company policy"""
    try:
        with open(app.config['COMPANY_POLICY'], 'r') as f:
            policy = json.load(f)
        return jsonify(policy)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/search')
def search():
    """Traditional search endpoint (kept for backward compatibility)"""
    helper = RealEstateQueryHelper(app.config['DATABASE'])
    
    criteria = {}
    if request.args.get('min_price'):
        criteria['min_price'] = int(request.args.get('min_price'))
    if request.args.get('max_price'):
        criteria['max_price'] = int(request.args.get('max_price'))
    if request.args.get('beds'):
        criteria['beds'] = int(request.args.get('beds'))
    if request.args.get('borough'):
        criteria['borough'] = request.args.get('borough')
    
    criteria['limit'] = int(request.args.get('limit', 50))
    
    properties = helper.search_properties(**criteria)
    
    # Build results HTML (simplified version)
    html = f'''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Search Results</title>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <style>
            * {{ margin: 0; padding: 0; box-sizing: border-box; }}
            body {{ 
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
                background: #f5f5f5;
                padding: 20px;
            }}
            .container {{ max-width: 1200px; margin: 0 auto; }}
            .back-link {{ 
                display: inline-block;
                color: #667eea;
                text-decoration: none;
                margin-bottom: 20px;
                font-size: 1.1rem;
            }}
            .property-card {{
                background: white;
                border-radius: 8px;
                padding: 20px;
                margin-bottom: 15px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }}
            .price {{ 
                font-size: 1.8rem; 
                color: #667eea; 
                font-weight: bold;
            }}
            .address {{ color: #333; margin: 10px 0; }}
            .specs {{ color: #666; font-size: 0.9rem; }}
        </style>
    </head>
    <body>
        <div class="container">
            <a href="/" class="back-link">← Back to Home</a>
            <h1>Found {len(properties)} Properties</h1>
    '''
    
    if properties:
        for prop in properties:
            html += f'''
            <div class="property-card">
                <div class="price">${prop['price']:,}</div>
                <div class="address">{prop['address']}</div>
                <div class="specs">
                    {prop.get('beds', 'N/A')} beds • 
                    {prop.get('baths', 'N/A')} baths • 
                    {prop.get('sqft', 'N/A'):,} sqft
                </div>
                <a href="/property/{prop['property_id']}">View Details</a>
            </div>
            '''
    else:
        html += '<div class="property-card"><p>No properties found. Try adjusting your search criteria.</p></div>'
    
    html += '''
        </div>
    </body>
    </html>
    '''
    
    helper.close()
    return html

@app.route('/property/<int:property_id>')
def property_detail(property_id):
    """Show detailed property information"""
    helper = RealEstateQueryHelper(app.config['DATABASE'])
    analysis = helper.get_property_price_analysis(property_id)
    
    if 'error' in analysis:
        helper.close()
        return f"<h1>Property not found</h1><a href='/'>Back to search</a>"
    
    prop = analysis['property']
    amenities = analysis.get('nearby_amenities', {})
    
    # Build detailed view (simplified)
    html = f'''
    <!DOCTYPE html>
    <html>
    <head>
        <title>Property Details - {prop['address']}</title>
        <meta charset="UTF-8">
        <style>
            * {{ margin: 0; padding: 0; box-sizing: border-box; }}
            body {{ 
                font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Arial, sans-serif;
                background: #f5f5f5;
                padding: 20px;
            }}
            .container {{ max-width: 1200px; margin: 0 auto; }}
            .back-link {{ 
                display: inline-block;
                color: #667eea;
                text-decoration: none;
                margin-bottom: 20px;
                font-size: 1.1rem;
            }}
            .main-card {{
                background: white;
                border-radius: 8px;
                padding: 40px;
                margin-bottom: 20px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }}
            .price {{ 
                font-size: 3rem; 
                color: #667eea; 
                font-weight: bold;
                margin-bottom: 10px;
            }}
            .address {{
                font-size: 1.5rem;
                color: #333;
                margin-bottom: 20px;
            }}
            .section {{
                background: white;
                border-radius: 8px;
                padding: 30px;
                margin-bottom: 20px;
                box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            }}
            .section h2 {{
                color: #333;
                margin-bottom: 20px;
                font-size: 1.8rem;
            }}
        </style>
    </head>
    <body>
        <div class="container">
            <a href="javascript:history.back()" class="back-link">← Back to Results</a>
            
            <div class="main-card">
                <div class="price">${prop['price']:,}</div>
                <div class="address">{prop['address']}</div>
                <p>{prop['beds']} beds • {prop['baths']} baths • {prop['sqft']:,} sqft</p>
            </div>
    '''
    
    # Nearby schools
    if amenities.get('schools'):
        html += f'''
        <div class="section">
            <h2>🏫 Nearby Schools ({len(amenities['schools'])} within 1km)</h2>
            <ul>
        '''
        for school in amenities['schools'][:10]:
            html += f"<li>{school['name']} - {school['distance_km']} km away</li>"
        html += '</ul></div>'
    
    # Crime statistics
    if amenities.get('crime_stats'):
        crime_stats = amenities['crime_stats']
        crime_count = crime_stats.get('total_crimes', 0)
        
        if crime_count < 10:
            safety_level = "Low Crime Area 🟢"
        elif crime_count < 30:
            safety_level = "Moderate Crime Area 🟡"
        else:
            safety_level = "Higher Crime Area 🔴"
        
        html += f'''
        <div class="section">
            <h2>🛡️ Crime & Safety Statistics</h2>
            <p><strong>Safety Level:</strong> {safety_level}</p>
            <p><strong>Total Incidents (within 1km):</strong> {crime_count}</p>
        </div>
        '''
    
    html += '''
        </div>
    </body>
    </html>
    '''
    
    helper.close()
    return html

@app.route('/api/properties')
def api_properties():
    """API endpoint for property search"""
    helper = RealEstateQueryHelper(app.config['DATABASE'])
    
    criteria = {}
    if request.args.get('min_price'):
        criteria['min_price'] = int(request.args.get('min_price'))
    if request.args.get('max_price'):
        criteria['max_price'] = int(request.args.get('max_price'))
    if request.args.get('beds'):
        criteria['beds'] = int(request.args.get('beds'))
    if request.args.get('borough'):
        criteria['borough'] = request.args.get('borough')
    
    criteria['limit'] = int(request.args.get('limit', 50))
    
    properties = helper.search_properties(**criteria)
    helper.close()
    
    return jsonify(properties)

@app.route('/api/property/<int:property_id>')
def api_property_detail(property_id):
    """API endpoint for property details"""
    helper = RealEstateQueryHelper(app.config['DATABASE'])
    analysis = helper.get_property_price_analysis(property_id)
    helper.close()
    
    return jsonify(analysis)

if __name__ == '__main__':
    print("="*60)
    print("NYC Real Estate Finder with AI Chatbot")
    print("="*60)
    print("\nStarting server...")
    print("Open your browser to: http://localhost:5000")
    print("\nAPI Endpoints:")
    print("  POST /api/chat - Chat with AI assistant")
    print("  POST /api/chat/reset - Reset conversation")
    print("  GET /api/policy - Get company policy")
    print("  GET /api/properties - Search properties")
    print("  GET /api/property/<id> - Get property details")
    print("\nPress Ctrl+C to stop the server")
    print("="*60)
    
    app.run(debug=True, host='0.0.0.0', port=5000)
