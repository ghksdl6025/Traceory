from tools.rag_retriever import retrieve_policy_chunks

def main():
    queries = [
        "What does the policy say about shipment delays?",
        "Is approval taking too long?",
        "What is the SLA for invoice sending?",
        "What should I check for bottlenecks?"
    ]

    for query in queries:
        print("\n" + "=" * 80)
        print(f"Query: {query}")

        results = retrieve_policy_chunks(query=query, top_k=3)
        
        for result in results:
            print("-" * 80)
            print(f"Rank: {result['rank']}")
            print(f"Heading: {result['heading']}")
            print(f"Similarity: {result['similarity']}")
            print(f"Text: {result['text'][:300]}...")

if __name__ == "__main__":
    main()