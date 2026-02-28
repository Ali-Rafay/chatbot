#!/usr/bin/env python3
"""
Real Estate Chatbot Handler using GitHub Models API (DeepSeek)
Handles natural language queries and fetches property data based on user preferences
"""

import os
import json
import requests
from typing import Dict, List, Any, Optional
from query_helper import RealEstateQueryHelper

class RealEstateChatbot:
    def __init__(self, db_path: str, company_policy_path: str = "company_policy.json"):
        """Initialize chatbot with database and company policy"""
        self.db_helper = RealEstateQueryHelper(db_path)
        
        # GitHub Models API configuration
        self.token = os.getenv("GITHUB_TOKEN", "")
        self.endpoint = "https://models.inference.ai.azure.com"
        self.model_name = "gpt-4o"
        
        # Load company policy
        self.company_policy = self.load_company_policy(company_policy_path)
        
        # Conversation history
        self.conversation_history = []
        
    def load_company_policy(self, policy_path: str) -> Dict:
        """Load company policy from JSON file"""
        try:
            if os.path.exists(policy_path):
                with open(policy_path, 'r') as f:
                    return json.load(f)
            else:
                # Default policy if file doesn't exist
                return {
                    "min_price": 100000,
                    "max_price": 5000000,
                    "supported_boroughs": ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"],
                    "max_search_radius_km": 2.0,
                    "min_amenities": {
                        "schools": 1,
                        "hospitals": 0,
                        "transit_stations": 1
                    },
                    "service_areas": {
                        "Manhattan": {"min_price": 300000, "max_price": 5000000},
                        "Brooklyn": {"min_price": 200000, "max_price": 3000000},
                        "Queens": {"min_price": 150000, "max_price": 2000000},
                        "Bronx": {"min_price": 100000, "max_price": 1500000},
                        "Staten Island": {"min_price": 150000, "max_price": 2000000}
                    },
                    "guidelines": [
                        "We specialize in residential properties in all NYC boroughs",
                        "Properties must meet minimum safety standards based on crime data",
                        "We prioritize properties with good school and transit access",
                        "Price negotiations are available for qualified buyers",
                        "Virtual tours available for all listings"
                    ],
                    "restrictions": [
                        "No commercial properties",
                        "Properties must have valid coordinates",
                        "Minimum 1 bedroom requirement"
                    ]
                }
        except Exception as e:
            print(f"Error loading company policy: {e}")
            return {}
    
    def get_system_prompt(self) -> str:
        """Generate system prompt with company policy"""
        policy_text = json.dumps(self.company_policy, indent=2)
        
        return f"""You are a professional NYC Real Estate Assistant powered by a comprehensive database.

COMPANY POLICY & GUIDELINES:
{policy_text}

YOUR CAPABILITIES:
- Search properties by price, bedrooms, bathrooms, borough
- Find nearby schools, hospitals, and transit stations
- Provide crime and safety statistics
- Calculate distances to amenities
- Recommend properties based on user preferences

DATABASE AVAILABLE:
- 4,801 properties across all NYC boroughs
- 1,821 schools with exact locations
- 78 healthcare facilities
- 496 subway stations
- 50,000+ crime records

RESPONSE STYLE:
- Be professional, friendly, and helpful
- Ask clarifying questions when needed
- Always stay within company policy guidelines
- Provide specific data from the database
- Mention when requirements exceed policy limits
- Format property information clearly

TOOLS YOU CAN USE:
When you need to search for properties or analyze data, respond with a JSON tool call:

{{
  "action": "search_properties",
  "parameters": {{
    "min_price": number,
    "max_price": number,
    "beds": number,
    "borough": "string",
    "min_schools": number,
    "min_hospitals": number,
    "min_transit": number
  }}
}}

{{
  "action": "get_property_details",
  "parameters": {{
    "property_id": number
  }}
}}

{{
  "action": "check_policy_compliance",
  "parameters": {{
    "requirements": {{}}
  }}
}}

IMPORTANT: Always verify user requirements against company policy before searching. If a request violates policy (e.g., price too low/high, unsupported borough), politely explain the limitation and suggest alternatives within policy."""

    def call_github_api(self, messages: List[Dict]) -> str:
        """Call GitHub Models API"""
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}"
        }
        
        payload = {
            "messages": messages,
            "model": self.model_name,
            "temperature": 0.7,
            "max_tokens": 1500,
            "top_p": 0.95
        }
        
        try:
            response = requests.post(
                self.endpoint + "/chat/completions",
                headers=headers,
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            
            result = response.json()
            return result['choices'][0]['message']['content']
            
        except requests.exceptions.RequestException as e:
            return f"Error calling API: {str(e)}"
        except Exception as e:
            return f"Unexpected error: {str(e)}"
    
    def extract_tool_call(self, response: str) -> Optional[Dict]:
        """Extract tool call from LLM response"""
        try:
            # Look for JSON in the response
            start = response.find('{')
            end = response.rfind('}') + 1
            
            if start != -1 and end > start:
                json_str = response[start:end]
                tool_call = json.loads(json_str)
                
                if 'action' in tool_call:
                    return tool_call
        except:
            pass
        
        return None
    
    def execute_tool(self, tool_call: Dict) -> Dict:
        """Execute tool based on action"""
        action = tool_call.get('action')
        params = tool_call.get('parameters', {})
        
        if action == 'search_properties':
            return self.search_properties_tool(params)
        elif action == 'get_property_details':
            return self.get_property_details_tool(params)
        elif action == 'check_policy_compliance':
            return self.check_policy_tool(params)
        else:
            return {"error": f"Unknown action: {action}"}
    
    def check_policy_tool(self, params: Dict) -> Dict:
        """Check if requirements comply with company policy"""
        requirements = params.get('requirements', {})
        violations = []
        warnings = []
        
        # Check price range
        min_price = requirements.get('min_price', 0)
        max_price = requirements.get('max_price', float('inf'))
        
        if min_price < self.company_policy['min_price']:
            violations.append(f"Minimum price ${min_price:,} is below our policy minimum of ${self.company_policy['min_price']:,}")
        
        if max_price > self.company_policy['max_price']:
            warnings.append(f"Maximum price ${max_price:,} exceeds typical range. We have limited inventory above ${self.company_policy['max_price']:,}")
        
        # Check borough
        borough = requirements.get('borough')
        if borough and borough not in self.company_policy['supported_boroughs']:
            violations.append(f"Borough '{borough}' is not in our service area. Supported: {', '.join(self.company_policy['supported_boroughs'])}")
        
        # Check borough-specific limits
        if borough and borough in self.company_policy['service_areas']:
            area_policy = self.company_policy['service_areas'][borough]
            if min_price < area_policy['min_price']:
                violations.append(f"{borough} minimum price is ${area_policy['min_price']:,}")
            if max_price > area_policy['max_price']:
                warnings.append(f"{borough} typical max is ${area_policy['max_price']:,}")
        
        return {
            "compliant": len(violations) == 0,
            "violations": violations,
            "warnings": warnings,
            "policy": self.company_policy
        }
    
    def search_properties_tool(self, params: Dict) -> Dict:
        """Search properties with amenity filtering"""
        # Extract search parameters
        min_price = params.get('min_price')
        max_price = params.get('max_price')
        beds = params.get('beds')
        borough = params.get('borough')
        min_schools = params.get('min_schools', 0)
        min_hospitals = params.get('min_hospitals', 0)
        min_transit = params.get('min_transit', 0)
        
        # Search properties
        properties = self.db_helper.search_properties(
            min_price=min_price,
            max_price=max_price,
            beds=beds,
            borough=borough,
            limit=50
        )
        
        # Filter by amenities if required
        if min_schools > 0 or min_hospitals > 0 or min_transit > 0:
            filtered_properties = []
            
            for prop in properties:
                if not prop.get('latitude') or not prop.get('longitude'):
                    continue
                
                # Count nearby amenities
                schools = self.db_helper.get_nearby_schools(
                    prop['latitude'], prop['longitude'], radius_km=1.0
                )
                hospitals = self.db_helper.get_nearby_hospitals(
                    prop['latitude'], prop['longitude'], radius_km=1.0
                )
                transit = self.db_helper.get_nearby_transit(
                    prop['latitude'], prop['longitude'], radius_km=1.0
                )
                
                # Check if meets requirements
                if (len(schools) >= min_schools and 
                    len(hospitals) >= min_hospitals and 
                    len(transit) >= min_transit):
                    
                    prop['amenity_counts'] = {
                        'schools': len(schools),
                        'hospitals': len(hospitals),
                        'transit': len(transit)
                    }
                    filtered_properties.append(prop)
            
            properties = filtered_properties
        
        return {
            "total_found": len(properties),
            "properties": properties[:10],  # Return top 10
            "search_params": params
        }
    
    def get_property_details_tool(self, params: Dict) -> Dict:
        """Get detailed property information"""
        property_id = params.get('property_id')
        
        if not property_id:
            return {"error": "property_id required"}
        
        analysis = self.db_helper.get_property_price_analysis(property_id)
        return analysis
    
    def format_properties_response(self, results: Dict) -> str:
        """Format property search results for user"""
        if results.get('error'):
            return f"❌ {results['error']}"
        
        total = results.get('total_found', 0)
        properties = results.get('properties', [])
        
        if total == 0:
            return "I couldn't find any properties matching your criteria. Would you like to adjust your requirements?"
        
        response = f"🏠 Found {total} properties matching your criteria"
        if total > 10:
            response += f" (showing top 10)"
        response += ":\n\n"
        
        for i, prop in enumerate(properties, 1):
            response += f"{i}. **${prop['price']:,}** - {prop['address']}\n"
            response += f"   📐 {prop.get('beds', 'N/A')} beds, {prop.get('baths', 'N/A')} baths, {prop.get('sqft', 'N/A'):,} sqft\n"
            
            if 'amenity_counts' in prop:
                counts = prop['amenity_counts']
                response += f"   📍 Nearby: {counts['schools']} schools, {counts['hospitals']} hospitals, {counts['transit']} transit\n"
            
            response += f"   🔗 Property ID: {prop['property_id']}\n\n"
        
        response += "\n💡 Want details on any property? Just ask for the Property ID!"
        return response
    
    def chat(self, user_message: str) -> str:
        """Main chat interface"""
        # Add user message to history
        self.conversation_history.append({
            "role": "user",
            "content": user_message
        })
        
        # Prepare messages for API
        messages = [
            {"role": "system", "content": self.get_system_prompt()}
        ] + self.conversation_history
        
        # Get LLM response
        llm_response = self.call_github_api(messages)
        
        # Check if response contains a tool call
        tool_call = self.extract_tool_call(llm_response)
        
        if tool_call:
            # Execute tool
            tool_result = self.execute_tool(tool_call)
            
            # Format results for specific actions
            if tool_call['action'] == 'search_properties':
                formatted_result = self.format_properties_response(tool_result)
            elif tool_call['action'] == 'check_policy_compliance':
                if tool_result['compliant']:
                    formatted_result = "✅ Your requirements are within our company policy. Let me search for properties..."
                else:
                    formatted_result = "⚠️ Policy Issues:\n" + "\n".join(f"- {v}" for v in tool_result['violations'])
                    if tool_result['warnings']:
                        formatted_result += "\n\n⚡ Notes:\n" + "\n".join(f"- {w}" for w in tool_result['warnings'])
            else:
                formatted_result = json.dumps(tool_result, indent=2)
            
            # Add tool result to conversation
            self.conversation_history.append({
                "role": "assistant",
                "content": llm_response
            })
            
            self.conversation_history.append({
                "role": "system",
                "content": f"Tool execution result: {json.dumps(tool_result)}"
            })
            
            # Get final response from LLM with tool results
            messages = [
                {"role": "system", "content": self.get_system_prompt()}
            ] + self.conversation_history
            
            final_response = self.call_github_api(messages)
            
            # Return formatted tool result + LLM commentary
            full_response = formatted_result + "\n\n" + final_response
        else:
            full_response = llm_response
        
        # Add assistant response to history
        self.conversation_history.append({
            "role": "assistant",
            "content": full_response
        })
        
        # Keep conversation history manageable (last 10 exchanges)
        if len(self.conversation_history) > 20:
            self.conversation_history = self.conversation_history[-20:]
        
        return full_response
    
    def reset_conversation(self):
        """Reset conversation history"""
        self.conversation_history = []
    
    def close(self):
        """Close database connection"""
        self.db_helper.close()
