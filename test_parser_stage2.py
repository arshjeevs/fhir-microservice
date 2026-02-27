#!/usr/bin/env python3
"""Quick validation test for Stage 2 parser improvements."""

import sys
from parser import parse_pdf_to_markdown, ParserRetryExhaustedError, ParserTimeoutError

def test_parser_with_sample():
    """Test the enhanced parser with a sample PDF."""
    test_pdf = "data/test/Diagnostic Report/Test 1.pdf"
    
    print(f"Testing enhanced parser with: {test_pdf}")
    print("-" * 60)
    
    try:
        markdown_content, metadata = parse_pdf_to_markdown(test_pdf)
        
        print("✓ Parser succeeded")
        print(f"  File size: {metadata.file_size_bytes:,} bytes")
        print(f"  File hash: {metadata.file_hash[:16]}...")
        print(f"  Parse duration: {metadata.parse_duration_seconds}s")
        print(f"  Retry count: {metadata.retry_count}")
        print(f"  Markdown length: {metadata.markdown_length:,} chars")
        print(f"  Snapshot saved: {metadata.markdown_snapshot_path}")
        print(f"  Timestamp: {metadata.timestamp}")
        
        if metadata.markdown_snapshot_path:
            print(f"\n✓ Markdown snapshot archived at: {metadata.markdown_snapshot_path}")
        
        print(f"\nFirst 200 chars of markdown:\n{markdown_content[:200]}...")
        
        return 0
        
    except ParserRetryExhaustedError as e:
        print(f"✗ Parser failed after retries: {e}")
        return 1
        
    except ParserTimeoutError as e:
        print(f"✗ Parser timeout: {e}")
        return 1
        
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(test_parser_with_sample())
