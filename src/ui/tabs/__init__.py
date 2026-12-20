"""Gradio tab layouts — one module per tab.

Each module exports a single ``build()`` that renders its tab inside a
``gr.Tab(...)`` block; the entrypoint (``ui/app.py``) calls them all inside a
shared ``gr.Tabs()``.
"""
