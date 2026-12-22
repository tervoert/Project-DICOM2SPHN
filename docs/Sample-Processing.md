# SPHN SampleProcessing: predecessors, the self reference and `model_rebuild()`

The SPHN SampleProcessing is "a process that prepares a sample for a subsequent process". A sample usually goes through several processing steps, one after the other, and SPHN links each step to the step(s) before it with `sphn:hasPredecessor`. The predecessors are SampleProcessings themselves, so the class refers to itself.

This note explains the `has_predecessor_list` field of [sphn_sample_processing.py](../src/dicom2sphn/sphn_concepts/sphn_sample_processing.py), how the self reference works in Python and pydantic, and what `model_rebuild()` at the end of the file does. The conversion uses the SampleProcessing for the sampling steps of whole-slide images, and its SDPI subclass Staining for the staining steps (see [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn)).

## `has_predecessor_list`: the order of the processing steps

```python
has_input_list: list[SPHNSample]|None=None                  # (0:n) SPHN Sample
has_output_list: list[SPHNSample]|None=None                 # (0:n) SPHN Sample
has_predecessor_list: list[SPHNSampleProcessing]|None=None  # (0:n) SPHN SampleProcessing
```

In the SPHN 2027.1 schema, `sphn:hasPredecessor` of a SampleProcessing has no maximum (0:n) and its values must be SampleProcessings. A step can have several predecessors, for example when two preparations come together in one step.

The predecessors and the samples describe two different things:

* `has_input_list` and `has_output_list` say **which samples** a step uses and makes.
* `has_predecessor_list` says **which steps came before**. The order of the steps is stated explicitly. It does not have to be derived from the samples, and it also holds when a step has no sample of its own in the data.

An example from pathology, the SDPI preparation of slides for whole-slide imaging (see [Staining-and-Markers.md](Staining-and-Markers.md)). A tissue sample is taken from the patient (here with a biopsy), then fixed and embedded into a Tissue Block, two Tissue Sections are cut from the block, and each section gets its own staining: H&E on the first, an immunohistochemistry (IHC) for the estrogen receptor on the second. Each section lies on a Histology Slide, which is scanned into a Whole Slide Imaging Series.

```
 [sample retrieval] ──► Sample (tissue) ──► [fixation and embedding] ──► Tissue Block ──► [sectioning] ──┬──► Tissue Section 1 ──► [Staining H&E]
                                                                                                         └──► Tissue Section 2 ──► [Staining ER IHC]

 hasPredecessor:  [fixation and embedding] ──► [sample retrieval]
                  [sectioning]             ──► [fixation and embedding]
                  [Staining H&E]           ──► [sectioning]
                  [Staining ER IHC]        ──► [sectioning]

 Whole Slide Imaging Series ── hasSlide ──► Histology Slide ── hasSample ──► Tissue Section 1   (the same for section 2)
```

The steps and samples in the SDPI model:

| Step | SDPI / SPHN concept | Input | Output | Predecessor | Code |
|---|---|---|---|---|---|
| sample retrieval | SPHN Sample Processing | – | SPHN Sample (the tissue: 119376003 \|Tissue specimen\|, fixation type *Neutral Buffered Formalin*) | – | 118292001 \|Removal (procedure)\| or a descendant, here 86273004 \|Biopsy (procedure)\|; another example is 38102005 \|Cholecystectomy (procedure)\| |
| fixation and embedding | SPHN Sample Processing | SPHN Sample (the tissue) | Tissue Block | sample retrieval | 9265001 \|Specimen processing (procedure)\| or a descendant, here 787376009 \|Preparation of formalin fixed paraffin embedded tissue specimen (procedure)\| |
| sectioning | SPHN Sample Processing | Tissue Block | Tissue Section 1 and 2 | fixation and embedding | 434288009 \|Procedure on tissue block (procedure)\| or a descendant, here 434472006 \|Sectioning of tissue block (procedure)\| |
| H&E | SDPI Staining | Tissue Section 1 | – | sectioning | 104210008 \|Hematoxylin and eosin stain method\| |
| ER IHC | SDPI Staining, with an Antibody (target ER, clone SP1) | Tissue Section 2 | – | sectioning | 13269000 \|Immunocytochemical stain\| |

Some points of the SDPI model show here:

* **The sample retrieval has no input.** It is the first step: the tissue comes from the patient, not from another sample. SPHN allows this, because *has input* is 0:n. Its code is 118292001 \|Removal (procedure)\| or a descendant. This covers tissue (86273004 \|Biopsy (procedure)\|, 65801008 \|Excision (procedure)\|) and liquids (82078001 \|Collection of blood specimen for laboratory (procedure)\|, 231061006 \|Cerebrospinal fluid collection (procedure)\|, 14766002 \|Aspiration (procedure)\|). Use the collection, not the puncture: 22778000 \|Venipuncture (procedure)\| and 277762005 \|Lumbar puncture (procedure)\| are not removals, because they only describe the access and can also be done without taking a sample.
* **The step after the retrieval is a specimen processing, not a removal.** Its code is 9265001 \|Specimen processing (procedure)\| or, better, the most specific descendant that is known: 787376009 for a formalin fixed, paraffin embedded block, 27872000 \|Specimen freezing (procedure)\| for a frozen one, 73373003 \|Specimen centrifugation (procedure)\| for a liquid.
* **A liquid usually has no Tissue Block and no Tissue Section.** The output of the processing is then a general SPHN Sample (e.g. the cell material for a smear), and the Histology Slide points to that sample: *has sample* allows every SPHN Sample.
* **A Staining has no output.** The stained section is the same physical section as the input, so the output stays empty (see [Staining-and-Markers.md](Staining-and-Markers.md#staining)).
* **The slide is not a sample.** The Histology Slide is reached through the section (`hasSample`), and the Whole Slide Imaging Series points to the slide (`hasSlide`). No processing step has the slide as input or output.
* **Two steps share a predecessor.** Both stainings have the sectioning as predecessor; the chain is a tree, not a single line.

The conversion writes the sample retrieval (since 2026-12-22): each collection step of a whole-slide DICOM file gives an SPHN SampleProcessing without input, with the collected sample as output and the collection method as code if it is 118292001 \|Removal\| or a descendant. The next step (the sampling step, or the Staining when the collected specimen is on the slide) has it as predecessor. Like the samples, it is only written when the collection step has a date; see [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md#current-state-in-dicom2sphn).

The example below uses only SPHN classes, so it also works without the SDPI schema: the Tissue Block and Tissue Sections are an `SPHNSample` with the SNOMED CT material type of the SDPI meaning binding, and the stainings an `SPHNSampleProcessing` with the staining code. With the SDPI schema, use the classes `SDPITissueBlock`, `SDPITissueSection` and `SDPIStaining` of [sdpi_concepts](../src/dicom2sphn/sdpi_concepts) instead. The antibody, the slide and the series are left out:

```python
def snomed(identifier, name):
    return SPHNCode(sphn_schema=schema, has_coding_system_and_version="SNOMED", has_identifier=identifier, has_name=name)

def sample(material_code, collected):
    return SPHNSample(sphn_schema=schema, has_subject_pseudo_identifier=subject, has_source_system_list=[source_system],
                      has_collection_datetime=collected, has_material_type_code_list=[material_code],
                      has_fixation_type="NeutralBufferedFormalin")

tissue    = sample(snomed("119376003", "Tissue specimen (specimen)"), collected)
block     = sample(snomed("1201985008", "Tissue block specimen (specimen)"), collected)     # SDPI Tissue Block
section_1 = sample(snomed("430856003", "Tissue section (specimen)"), collected)            # SDPI Tissue Section
section_2 = sample(snomed("430856003", "Tissue section (specimen)"), collected)            # SDPI Tissue Section

retrieval = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],            # no input
                                 has_code=snomed("86273004", "Biopsy (procedure)"),
                                 has_start_datetime=collected, has_output_list=[tissue])

embedding = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],
                                 has_code=snomed("787376009", "Preparation of formalin fixed paraffin embedded tissue specimen (procedure)"),
                                 has_input_list=[tissue], has_output_list=[block],
                                 has_predecessor_list=[retrieval])

sectioning = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],
                                  has_code=snomed("434472006", "Sectioning of tissue block (procedure)"),
                                  has_input_list=[block], has_output_list=[section_1, section_2],
                                  has_predecessor_list=[embedding])

he_staining = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],         # SDPI Staining
                                   has_code=snomed("104210008", "Hematoxylin and eosin stain method (procedure)"),
                                   has_input_list=[section_1], has_predecessor_list=[sectioning])

ihc_staining = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],        # SDPI Staining
                                    has_code=snomed("13269000", "Immunocytochemical stain (procedure)"),
                                    has_input_list=[section_2], has_predecessor_list=[sectioning])
```

A predecessor must be created before the step that refers to it, so the chain is built from the first step to the last.

The validator `validate_predecessor_list` accepts `None` or a non-empty list of SPHNSampleProcessing objects. An empty list is refused, as for all other 0:n lists of the package: "no predecessor" is written as `None`.

### Cycles

The steps must not form a cycle (A is the predecessor of B and B the predecessor of A). The schema has no rule against it, and pydantic cannot check it, because objects can be linked after they are created. Two functions follow the predecessors, and handle a cycle differently:

* **`get_json_dict()`** adds the step to the `content` **before** it writes its predecessors. When a cycle leads back to a step that is already in the `content`, only its reference is returned and the recursion stops. A wrong cycle therefore still gives a finite JSON (tested in `test_sample_processing_cycle_does_not_recurse_forever`).
* **`__eq__()`** compares the predecessors by their content, recursively, as all lists of the package are compared (`UnorderedList`). With a cycle this never ends and Python raises a `RecursionError`. This is noted at the function.

### In the JSON

A SampleProcessing is a core concept: it is written once to the `content` list `sphn:SampleProcessing`, and the other concepts refer to it by its `id`. The predecessors are therefore only references, and each step of the chain is written once, also when several steps share a predecessor:

```json
"sphn:SampleProcessing": [
  {
    "id": "c0d1...",
    "sphn:hasCode":        {"id": "<104210008>"},
    "sphn:hasInput":       [{"id": "<section 1>"}],
    "sphn:hasPredecessor": [{"id": "9a7e..."}],
    "sphn:hasSourceSystem": [{"id": "..."}]
  },
  {
    "id": "9a7e...",
    "sphn:hasCode":        {"id": "<434472006>"},
    "sphn:hasInput":       [{"id": "<block>"}],
    "sphn:hasOutput":      [{"id": "<section 1>"}, {"id": "<section 2>"}],
    "sphn:hasPredecessor": [{"id": "5f42..."}],
    "sphn:hasSourceSystem": [{"id": "..."}]
  },
  {
    "id": "e3b8...",
    "sphn:hasCode":        {"id": "<13269000>"},
    "sphn:hasInput":       [{"id": "<section 2>"}],
    "sphn:hasPredecessor": [{"id": "9a7e..."}],
    "sphn:hasSourceSystem": [{"id": "..."}]
  },
  ...
]
```

The sectioning (`9a7e...`) is written once, although both stainings refer to it. Writing the two stainings (`he_staining.get_json_dict(content)` and `ihc_staining.get_json_dict(content)`) is enough: each writes its predecessors, they write theirs, and the samples are written to `sphn:Sample` on the way. A step that is already in the `content` is not written again.

## The self reference

The field `has_predecessor_list` uses the class's own name in its type, while the class is still being defined:

```python
class SPHNSampleProcessing(SPHNConcept):
    ...
    has_predecessor_list: list[SPHNSampleProcessing]|None=None
```

In plain Python this used to fail: a class body is run before the name `SPHNSampleProcessing` exists, so `list[SPHNSampleProcessing]` raised a `NameError`. The usual way around it was to write the type as a string, `list["SPHNSampleProcessing"]`, a *forward reference*.

The file starts with:

```python
from __future__ import annotations
```

With this import (PEP 563), Python does not evaluate any type annotation of the module: each annotation is stored as a string, here `'list[SPHNSampleProcessing] | None'`. The self reference can then be written without quotes. Since Python 3.14 annotations are evaluated lazily by default (PEP 649), so the self reference would also work without the import. The import makes the intent explicit and keeps the file working on older Python versions.

Pydantic needs the real type, not a string, because it builds its validator from the types when the class is created. It turns the string back into a type by looking up the names in the namespace of the module (and the class's own name, which it adds for this purpose). A name it cannot find yet is left open, and the model is marked as not complete (`__pydantic_complete__ = False`).

## `model_rebuild()`

```python
# Resolve the self reference in has_predecessor_list
SPHNSampleProcessing.model_rebuild()
```

`model_rebuild()` tells pydantic to resolve the open names again and to build the validator of the model, now that the whole module has been run and all names exist. It does nothing when the model is already complete.

For this self reference pydantic 2.13 (the version in `.conda`) resolves the name itself when the class is created; this was checked: the model is complete without the call, with and without the `__future__` import. The call is a **safety net**: it costs nothing and makes sure that the model is complete when the module has been imported, also with other pydantic versions or if the module changes.

`model_rebuild()` is really needed when a type refers to a name that does not exist yet when the class is created, for example:

* two classes that refer to each other, where the first one refers to the second one, which is defined later in the module;
* a class that refers to a class imported at the end of the module, or only under `if TYPE_CHECKING:`.

Without the call, pydantic tries the rebuild by itself at the first validation. If a name is still missing then, it raises a `PydanticUserError` like "`SPHNSampleProcessing` is not fully defined; you should define `...`, then call `SPHNSampleProcessing.model_rebuild()`". Calling `model_rebuild()` right after the definition gives this error at import time instead of later, in the middle of a conversion.

To check whether a model is complete:

```python
>>> SPHNSampleProcessing.__pydantic_complete__
True
```

## See also

* [sphn_sample_processing.py](../src/dicom2sphn/sphn_concepts/sphn_sample_processing.py) and [sphn_sample.py](../src/dicom2sphn/sphn_concepts/sphn_sample.py)
* The tests in [tests/unit/test_sample.py](../tests/unit/test_sample.py)
* Pydantic: [Forward annotations](https://docs.pydantic.dev/latest/concepts/forward_annotations/) and [`model_rebuild()`](https://docs.pydantic.dev/latest/api/base_model/#pydantic.BaseModel.model_rebuild)
* PEP 563 (postponed evaluation of annotations) and PEP 649 (deferred evaluation of annotations, Python 3.14)
