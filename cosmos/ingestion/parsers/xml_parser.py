"""XML parser for NASA ADS, arXiv, etc."""

import xml.etree.ElementTree as ET
from typing import Optional
import httpx
import structlog

from cosmos.logging import get_logger

logger = get_logger(__name__)

class XMLParser:
    """Parser for XML-based APIs (NASA ADS, arXiv)."""
    
    @staticmethod
    def parse_ads_response(xml_content: bytes) -> list[dict]:
        """Parse NASA ADS XML response into list of publication metadata."""
        root = ET.fromstring(xml_content)
        records = []
        
        for doc in root.findall(".//doc"):
            record = {}
            for field in doc.findall("str"):
                name = field.get("name")
                if name:
                    record[name] = field.text
            for field in doc.findall("arr"):
                name = field.get("name")
                if name:
                    record[name] = [str.text for str in field.findall("str")]
            
            records.append({
                "record_id": record.get("bibcode", ""),
                "title": record.get("title", [""])[0] if isinstance(record.get("title"), list) else record.get("title", ""),
                "authors": record.get("author", []),
                "abstract": record.get("abstract", ""),
                "categories": record.get("keyword", []),
                "published_date": record.get("pubdate", ""),
                "doi": record.get("doi", [""])[0] if isinstance(record.get("doi"), list) else record.get("doi", ""),
                "url": f"https://ui.adsabs.harvard.edu/abs/{record.get('bibcode', '')}/abstract",
                "raw_metadata": record,
            })
        
        return records
    
    @staticmethod
    def parse_arxiv_response(xml_content: bytes) -> list[dict]:
        """Parse arXiv Atom/XML response into list of publication metadata."""
        namespaces = {
            "atom": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom",
        }
        root = ET.fromstring(xml_content)
        records = []
        
        for entry in root.findall("atom:entry", namespaces):
            record = {}
            record["record_id"] = entry.find("atom:id", namespaces).text.split("/")[-1]
            record["title"] = entry.find("atom:title", namespaces).text.strip()
            record["authors"] = [
                author.find("atom:name", namespaces).text
                for author in entry.findall("atom:author", namespaces)
            ]
            record["abstract"] = entry.find("atom:summary", namespaces).text.strip()
            record["categories"] = [
                cat.get("term") for cat in entry.findall("atom:category", namespaces)
            ]
            record["published_date"] = entry.find("atom:published", namespaces).text
            record["updated_date"] = entry.find("atom:updated", namespaces).text
            
            arxiv_doi = entry.find("arxiv:doi", namespaces)
            record["doi"] = arxiv_doi.text if arxiv_doi is not None else None
            
            record["url"] = entry.find("atom:id", namespaces).text
            record["raw_metadata"] = {k: v for k, v in record.items() if k != "raw_metadata"}
            
            records.append(record)
        
        return records
    
    @staticmethod
    def parse_generic_xml(xml_content: bytes, xpath: str, field_mapping: dict) -> list[dict]:
        """Generic XML parser with configurable field mapping."""
        root = ET.fromstring(xml_content)
        records = []
        
        for elem in root.findall(xpath):
            record = {}
            for field_name, field_xpath in field_mapping.items():
                found = elem.find(field_xpath)
                if found is not None:
                    record[field_name] = found.text
            records.append(record)
        
        return records