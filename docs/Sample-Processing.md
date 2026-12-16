# SPHN SampleProcessing: predecessors, the self reference and `model_rebuild()`

The SPHN SampleProcessing is "a process that prepares a sample for a subsequent process". A sample usually goes through several processing steps, one after the other, and SPHN links each step to the step(s) before it with `sphn:hasPredecessor`. The predecessors are SampleProcessings themselves, so the class refers to itself.

This note explains the `has_predecessor_list` field of [sphn_sample_processing.py](../src/dicom2sphn/sphn_concepts/sphn_sample_processing.py), how the self reference works in Python and pydantic, and what `model_rebuild()` at the end of the file does. The SampleProcessing is not used by the conversion yet; it is meant for the whole-slide imaging work (see [Whole-Slide-Imaging.md](Whole-Slide-Imaging.md)).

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

An example from pathology, the preparation of a slide for whole-slide imaging:

```
 tissue ──► [fixation and embedding] ──► FFPE block ──► [sectioning] ──► section ──► [staining] ──► stained slide
                      ▲                                       │                            │
                      └──────────── hasPredecessor ───────────┘                            │
                                                              ▲                            │
                                                              └─────── hasPredecessor ─────┘
```

```python
embedding = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],
                                 has_input_list=[tissue], has_output_list=[block])

sectioning = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],
                                  has_input_list=[block], has_output_list=[section],
                                  has_predecessor_list=[embedding])

staining = SPHNSampleProcessing(sphn_schema=schema, has_source_system_list=[source_system],
                                has_input_list=[section], has_output_list=[slide],
                                has_predecessor_list=[sectioning])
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
    "sphn:hasInput":       [{"id": "<section>"}],
    "sphn:hasOutput":      [{"id": "<slide>"}],
    "sphn:hasPredecessor": [{"id": "9a7e..."}],
    "sphn:hasSourceSystem": [{"id": "..."}]
  },
  {
    "id": "9a7e...",
    "sphn:hasInput":       [{"id": "<block>"}],
    "sphn:hasOutput":      [{"id": "<section>"}],
    "sphn:hasPredecessor": [{"id": "5f42..."}],
    "sphn:hasSourceSystem": [{"id": "..."}]
  },
  ...
]
```

Writing the last step (`staining.get_json_dict(content)`) is enough: it writes its predecessors, they write theirs, and the samples are written to `sphn:Sample` on the way.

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
