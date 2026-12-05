from pinecone import Pinecone, ServerlessSpec
from pinecone import ServerlessSpec

pc = Pinecone(api_key="pcsk_5qzG1j_Nx65Kxekew9MeCCoLqpywNra4piADv6F5h91egdTj62JRFMk7xngzaTU6rnjjnn")
index_name = "smart-domain-vector"

if not pc.has_index(index_name):
    pc.create_index(
        name=index_name,
        vector_type="dense",
        dimension=1024,
        metric="cosine",
        spec=ServerlessSpec(
            cloud="aws",
            region="us-east-1"
        ),
        deletion_protection="disabled",
        tags={"environment": "development"}
    )