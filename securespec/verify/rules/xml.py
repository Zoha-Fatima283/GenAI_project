import xml.sax
import xml.sax.handler

from lxml import etree


def parsers(p):
    # ruleid: shipit-xml-external-entities-enabled
    etree.XMLParser(resolve_entities=True)
    # ruleid: shipit-xml-external-entities-enabled
    etree.XMLParser(load_dtd=True, no_network=True)
    # ruleid: shipit-xml-external-entities-enabled
    etree.XMLParser(no_network=False)
    # ruleid: shipit-xml-external-entities-enabled
    p.setFeature(xml.sax.handler.feature_external_ges, True)
    # ok: shipit-xml-external-entities-enabled
    etree.XMLParser(resolve_entities=False, no_network=True)
    # ok: shipit-xml-external-entities-enabled
    p.setFeature(xml.sax.handler.feature_external_ges, False)
