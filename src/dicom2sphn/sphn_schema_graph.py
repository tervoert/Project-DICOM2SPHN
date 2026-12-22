"""
sphn_schema_graph.py:
    Part of the example dicom2sphn package.
    It contains the SPHNSchemaGraph class, which represents the SPHN rdf schema graph and provides methods to interact with it.
"""
from pathlib import Path

from rdflib import Graph, Namespace, URIRef
from rdflib.namespace import OWL, RDF, RDFS, NamespaceManager

from .tools import is_clean_string

# Other Namespaces
SPHN     = Namespace("https://biomedit.ch/rdf/sphn-schema/sphn#")
SPHN_IND = Namespace("https://biomedit.ch/rdf/sphn-schema/sphn/individual#")
DCM      = Namespace("http://dicom.nema.org/resources/ontology/DCM/")
UCUM     = Namespace("https://biomedit.ch/rdf/sphn-resource/ucum/")
EDAM     = Namespace("http://edamontology.org/")
SNOMED   = Namespace("http://snomed.info/id/")

# The SDPI pathology extension (Swiss Digital Pathology Initiative), loaded with SPHNSchemaGraph.add_sdpi_schema()
SDPI     = Namespace("https://biomedit.ch/rdf/sphn-schema/sdpi#")
SDPI_IND = Namespace("https://biomedit.ch/rdf/sphn-schema/sdpi/individual#")

# The IRIs of the ontologies themselves (without '#'): they carry the owl:versionIRI
SPHN_ONTOLOGY = URIRef("https://biomedit.ch/rdf/sphn-schema/sphn")
SDPI_ONTOLOGY = URIRef("https://biomedit.ch/rdf/sphn-schema/sdpi")

# Future project?
# DMIB     = Namespace("https://biomedit.ch/rdf/sphn-schema/dmib#")
# DMIB_IND = Namespace("https://biomedit.ch/rdf/sphn-schema/dmib/individual#")
# Other Namespaces:
# RESOURCE = Namespace("https://biomedit.ch/rdf/sphn-resource/")

#
# The SPHN Schema Graph class representing the SPHN RDF schema graph and providing methods to interact with it.
#
class SPHNSchemaGraph:

    _file_path: Path
    _graph: Graph
    _version_iri: URIRef
    _sdpi_file_path: Path|None
    _sdpi_version_iri: URIRef|None
    _allowed_terminology_codes_cache: dict[tuple[URIRef, URIRef], frozenset[tuple[str, str]]]

    def __init__(self, sphn_rdf_schema_file_path: Path):
        """
        Initializes the instance
        """
        # Checks
        assert isinstance(sphn_rdf_schema_file_path, Path)
        assert sphn_rdf_schema_file_path.is_file()

        # Read the SPHN RDF schema file into a graph
        graph = Graph()
        graph.parse(sphn_rdf_schema_file_path)

        if len(graph) == 0:
            raise ValueError(f"SPHN RDF schema graph is empty after reading the file '{sphn_rdf_schema_file_path}'. Please check the file path and content.")

        # Save the graph and file path
        self._graph = graph
        self._allowed_terminology_codes_cache = {}
        self._file_path = sphn_rdf_schema_file_path
        self._sdpi_file_path = None
        self._sdpi_version_iri = None

        # Query for version
        version_iri = self.query_for_version()

        if version_iri is None:
            raise ValueError(f"SPHN RDF Schema version could not be found in the file '{sphn_rdf_schema_file_path}'. Please check the file path and content.")

        if not isinstance(version_iri, URIRef):
            raise TypeError("SPHN RDF Schema version has an invalid type.")

        # Save the version IRI
        self._version_iri = version_iri


    # -----------------------------------------------------------------------------------------------------------------
    # Public functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-07-06
    #
    def namespace_manager(self) -> NamespaceManager|None:
        """
        Gives the NamespaceManager
        """
        return self._graph.namespace_manager if self._graph is not None else None

    #
    # Edwin 2026-07-06
    #
    def get_version(self) -> URIRef:
        """
        Returns the SPHN schema version as a URIRef
        """

        return self._version_iri

    #
    # Edwin 2026-12-22
    #
    def add_sdpi_schema(self, sdpi_rdf_schema_file_path: Path) -> None:
        """
        Adds the SDPI RDF schema (the pathology extension of SPHN) to the graph of the SPHN schema.
        The SDPI classes refer to SPHN classes and properties (e.g. sdpi:WholeSlideImagingSeries is a subclass of
        sphn:ImagingSeries), so both must be in one graph for the value set and code checks.
        Raises a ValueError when the file is empty, has no SDPI version, or does not import the loaded SPHN schema version,
        and a RuntimeError when an SDPI schema was already added.
        """
        # Checks
        assert isinstance(sdpi_rdf_schema_file_path, Path)
        assert sdpi_rdf_schema_file_path.is_file()

        if self._sdpi_version_iri is not None:
            raise RuntimeError(f"An SDPI RDF schema was already added: '{self._sdpi_file_path}'.")

        # Read the file into its own graph first, to check it before it is merged
        sdpi_graph = Graph()
        sdpi_graph.parse(sdpi_rdf_schema_file_path)

        if len(sdpi_graph) == 0:
            raise ValueError(f"SDPI RDF schema graph is empty after reading the file '{sdpi_rdf_schema_file_path}'. Please check the file path and content.")

        sdpi_version_iri = sdpi_graph.value(subject=SDPI_ONTOLOGY, predicate=OWL.versionIRI, object=None, default=None, any=False)

        if not isinstance(sdpi_version_iri, URIRef):
            raise ValueError(f"SDPI RDF Schema version could not be found in the file '{sdpi_rdf_schema_file_path}'. Please check the file path and content.")

        # The SDPI schema is made for one SPHN schema version: it imports it with owl:imports
        if (SDPI_ONTOLOGY, OWL.imports, self._version_iri) not in sdpi_graph:
            raise ValueError(f"The SDPI RDF schema '{sdpi_rdf_schema_file_path}' (version '{sdpi_version_iri}') does not import the loaded "
                             f"SPHN RDF schema version '{self._version_iri}'.")

        # Merge: add the triples and the prefixes of the SDPI file. The prefixes of the SPHN schema are kept
        # (override=False), e.g. the SDPI file binds the empty prefix ':' to 'sdpi#'.
        for prefix, namespace in sdpi_graph.namespaces():
            if prefix:
                self._graph.bind(prefix, namespace, override=False)
        self._graph += sdpi_graph

        self._sdpi_file_path = sdpi_rdf_schema_file_path
        self._sdpi_version_iri = sdpi_version_iri

        # The cached allowed codes may change with the new triples
        self._allowed_terminology_codes_cache.clear()

    #
    # Edwin 2026-12-22
    #
    def has_sdpi_schema(self) -> bool:
        """
        Returns True when the SDPI RDF schema was added (add_sdpi_schema)
        """
        return self._sdpi_version_iri is not None

    #
    # Edwin 2026-12-22
    #
    def get_sdpi_version(self) -> URIRef|None:
        """
        Returns the SDPI schema version as a URIRef, or None when no SDPI schema was added
        """
        return self._sdpi_version_iri

    #
    # Edwin 2026-12-22
    #
    def is_sdpi_optical_filter_optical_path_location_value_set_member(self, optical_path_location: str) -> bool:
        """
        Checks if optical_path_location is a valid sdpi:OpticalFilter_opticalPathLocation value set member
            (e.g. 'LightPath', 'ImagePath'). False when no SDPI schema was added.
        """
        # Checks
        assert is_clean_string(optical_path_location)

        return bool((URIRef(SDPI_IND+optical_path_location), RDF.type, SDPI.OpticalFilter_opticalPathLocation) in self._graph)

    # -----------------------------------------------------------------------------------------------------------------
    # Tests if a given value is a member of a SPHN ValueSet
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-07-09
    #
    def is_sphn_data_provider_category_value_set_member(self, category: str) -> bool:
        """
        Checks if category is a valid sphn:DataProvider_category value set member
        """
        # Checks
        assert is_clean_string(category)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+category)
        pred_01 = RDF.type
        obj_01 = SPHN.DataProvider_category

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_source_system_purpose_value_set_member(self, purpose: str) -> bool:
        """
        Checks if purpose is a valid sphn:SourceSystem_purpose value set member
        """
        # Checks
        assert is_clean_string(purpose)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+purpose)
        pred_01 = RDF.type
        obj_01 = SPHN.SourceSystem_purpose

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_source_system_category_value_set_member(self, category: str) -> bool:
        """
        Checks if category is a valid sphn:SourceSystem_category value set member
        """
        # Checks
        assert is_clean_string(category)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+category)
        pred_01 = RDF.type
        obj_01 = SPHN.SourceSystem_category

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_comparator_value_set_member(self, comparator: str) -> bool:
        """
        Checks if comparator is a valid sphn:Comparator value set member
        """
        # Checks
        assert is_clean_string(comparator)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+comparator)
        pred_01 = RDF.type
        obj_01 = SPHN.Comparator

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_hash_algorithm_value_set_member(self, algorithm: str) -> bool:
        """
        Checks if algorithm is a valid sphn:Hash_algorithm value set member
        """
        # Checks
        assert is_clean_string(algorithm)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+algorithm)
        pred_01 = RDF.type
        obj_01 = SPHN.Hash_algorithm

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_data_compression_algorithm_type_value_set_member(self, type: str) -> bool:
        """
        Checks if type is a valid sphn:DataCompressionAlgorithm_type value set member
        """
        # Checks
        assert is_clean_string(type)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+type)
        pred_01 = RDF.type
        obj_01 = SPHN.DataCompressionAlgorithm_type

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_data_compression_algorithm_method_value_set_member(self, method: str) -> bool:
        """
        Checks if method is a valid sphn:DataCompressionAlgorithm_method value set member
        """
        # Checks
        assert is_clean_string(method)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+method)
        pred_01 = RDF.type
        obj_01 = SPHN.DataCompressionAlgorithm_method

        return bool((subj_01, pred_01, obj_01) in self._graph)


    #
    # Edwin 2026-07-09
    #
    def is_sphn_data_file_encoding_value_set_member(self, encoding: str) -> bool:
        """
        Checks if encoding is a valid sphn:DataFile_encoding value set member
        """
        # Checks
        assert is_clean_string(encoding)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+encoding)
        pred_01 = RDF.type
        obj_01 = SPHN.DataFile_encoding

        return bool((subj_01, pred_01, obj_01) in self._graph)


    #
    # Edwin 2026-07-09
    #
    def is_sphn_imaging_frame_content_qualification_value_set_member(self, content_qualification: str) -> bool:
        """
        Checks if content_qualification is a valid sphn:ImagingFrame_contentQualification value set member
        """
        # Checks
        assert is_clean_string(content_qualification)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+content_qualification)
        pred_01 = RDF.type
        obj_01 = SPHN.ImagingFrame_contentQualification

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-07-09
    #
    def is_sphn_imaging_frame_type_value_set_member(self, image_type: str) -> bool:
        """
        Checks if image_type is a valid sphn:ImagingFrame_type value set member
        """
        # Checks
        assert is_clean_string(image_type)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+image_type)
        pred_01 = RDF.type
        obj_01 = SPHN.ImagingFrame_type

        return bool((subj_01, pred_01, obj_01) in self._graph)


    #
    # Edwin 2026-08-13
    #
    def is_sphn_synchronization_method_value_set_member(self, method: str) -> bool:
        """
        Checks if method is a valid sphn:Synchronization_method value set member
        """
        # Checks
        assert is_clean_string(method)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+method)
        pred_01 = RDF.type
        obj_01 = SPHN.Synchronization_method

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-08-13
    #
    def is_sphn_synchronization_signal_source_value_set_member(self, signal_source: str) -> bool:
        """
        Checks if signal_source is a valid sphn:Synchronization_signalSource value set member
        """
        # Checks
        assert is_clean_string(signal_source)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+signal_source)
        pred_01 = RDF.type
        obj_01 = SPHN.Synchronization_signalSource

        return bool((subj_01, pred_01, obj_01) in self._graph)


    #
    # Edwin 2026-08-13
    #
    def is_sphn_cardiac_synchronization_method_value_set_member(self, method: str) -> bool:
        """
        Checks if method is a valid sphn:CardiacSynchronization_method value set member
        """
        # Checks
        assert is_clean_string(method)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+method)
        pred_01 = RDF.type
        obj_01 = SPHN.CardiacSynchronization_method

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-08-13
    #
    def is_sphn_cardiac_synchronization_signal_source_value_set_member(self, signal_source: str) -> bool:
        """
        Checks if signal_source is a valid sphn:CardiacSynchronization_signalSource value set member
        """
        # Checks
        assert is_clean_string(signal_source)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+signal_source)
        pred_01 = RDF.type
        obj_01 = SPHN.CardiacSynchronization_signalSource

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-08-13
    #
    def is_sphn_respiratory_synchronization_method_value_set_member(self, method: str) -> bool:
        """
        Checks if method is a valid sphn:RespiratorySynchronization_method value set member
        """
        # Checks
        assert is_clean_string(method)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+method)
        pred_01 = RDF.type
        obj_01 = SPHN.RespiratorySynchronization_method

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-08-13
    #
    def is_sphn_respiratory_synchronization_signal_source_value_set_member(self, signal_source: str) -> bool:
        """
        Checks if signal_source is a valid sphn:RespiratorySynchronization_signalSource value set member
        """
        # Checks
        assert is_clean_string(signal_source)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+signal_source)
        pred_01 = RDF.type
        obj_01 = SPHN.RespiratorySynchronization_signalSource

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-12-16
    #
    def is_sphn_sample_fixation_type_value_set_member(self, fixation_type: str) -> bool:
        """
        Checks if fixation_type is a valid sphn:Sample_fixationType value set member
        """
        # Checks
        assert is_clean_string(fixation_type)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+fixation_type)
        pred_01 = RDF.type
        obj_01 = SPHN.Sample_fixationType

        return bool((subj_01, pred_01, obj_01) in self._graph)

    #
    # Edwin 2026-12-16
    #
    def is_sphn_sample_primary_container_value_set_member(self, primary_container: str) -> bool:
        """
        Checks if primary_container is a valid sphn:Sample_primaryContainer value set member
        """
        # Checks
        assert is_clean_string(primary_container)

        # Create the triple
        subj_01 = URIRef(SPHN_IND+primary_container)
        pred_01 = RDF.type
        obj_01 = SPHN.Sample_primaryContainer

        return bool((subj_01, pred_01, obj_01) in self._graph)

    # -----------------------------------------------------------------------------------------------------------------
    # The allowed SNOMED CT and DCM codes of a property restriction
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-12-11
    #
    def get_allowed_terminology_codes(self, concept: URIRef, property: URIRef) -> frozenset[tuple[str, str]]:
        """
        Returns the SNOMED CT and DCM codes that the SPHN schema allows for a property of a concept, as a set of
            (coding system, identifier) pairs, e.g. {("DCM", "113041"), ("SNOMED", "256674009"), ...}.
        They are the members of the owl:unionOf in the owl:someValuesFrom restriction of the property, e.g. for
            sphn:ImagingMetric sphn:hasTypeCode. Other members (e.g. sphn:Code, sphn:Terminology) are not returned.
        The result is cached.
        """
        # Checks
        assert isinstance(concept, URIRef)
        assert isinstance(property, URIRef)

        key = (concept, property)
        if key in self._allowed_terminology_codes_cache:
            return self._allowed_terminology_codes_cache[key]

        sparql_query = """
            SELECT DISTINCT ?member
                WHERE {
                    ?concept rdfs:subClassOf ?class .
                    ?class owl:intersectionOf ?list .
                    ?list rdf:rest*/rdf:first ?restriction .
                    ?restriction owl:onProperty ?property ;
                                 owl:someValuesFrom ?union .
                    ?union owl:unionOf ?union_list .
                    ?union_list rdf:rest*/rdf:first ?member .
                }
        """
        query_result = self._graph.query(sparql_query, initNs={"rdf": RDF, "rdfs": RDFS, "owl": OWL},
                                         initBindings={"concept": concept, "property": property})

        codes: set[tuple[str, str]] = set()
        for row in query_result:
            member = str(row["member"])
            if member.startswith(str(SNOMED)):
                codes.add(("SNOMED", member[len(str(SNOMED)):]))
            elif member.startswith(str(DCM)):
                codes.add(("DCM", member[len(str(DCM)):]))

        result = frozenset(codes)
        self._allowed_terminology_codes_cache[key] = result
        return result

    #
    # Edwin 2026-12-11
    #
    def get_imaging_metric_type_codes(self) -> frozenset[tuple[str, str]]:
        """
        Returns the SNOMED CT and DCM codes allowed for sphn:ImagingMetric sphn:hasTypeCode, as (coding system, identifier) pairs
        """
        return self.get_allowed_terminology_codes(SPHN.ImagingMetric, SPHN.hasTypeCode)


    # -----------------------------------------------------------------------------------------------------------------
    # Private functions
    # -----------------------------------------------------------------------------------------------------------------

    #
    # Edwin 2026-07-07
    #
    def query_for_version(self) -> URIRef|None:
        """
        Returns the SPHN schema version as a URIRef
        """

        # There should only be one 'versionIRI' for SPHN, so we can use the 'value' function
        #   with 'any=false' raising an UniquenessError Exception in case more then one match was found
        #   with 'default=None' returning None in case no match was found
        # Note: the 'subject' uses '.../sphn' without a '#' at the end, because the 'versionIRI' is a property of the 'sphn' ontology itself, not of the 'sphn#' namespace
        version = self._graph.value(
            subject=SPHN_ONTOLOGY,
            predicate=OWL.versionIRI,
            object=None,
            default=None,
            any=False)

        # The returned value can be Node or None. The Node should be of type URIRef.
        assert version is None or isinstance(version, URIRef)

        return version

        # Alternative:

        ## Namespaces (prefix's) should already be in the ontology graph
        #sparql_query = """
        #    SELECT ?version
        #        WHERE {
        #            <https://biomedit.ch/rdf/sphn-schema/sphn> owl:versionIRI ?version .
        #        }
        #"""

        ## Run the Query
        #query_result = self.schema_graph.query(sparql_query)
        ## Should give one result
        #if len(query_result) != 1:
        #    # Error
        #    raise ValueError(f"Incorrect number of query results. Expected: '1', received: '{len(query_result)}'")
        #for row in query_result:
        #    return row["version"]
