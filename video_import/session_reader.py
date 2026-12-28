from urllib.parse import urlsplit,urljoin,parse_qs
from .reference import Extractor
import re
def read(context,site,url,lang):
    from . import adapters
    if site=='哔哩哔哩':return adapters.bili(context,url,lang)
    return adapters.platform(context,site,url,lang)
