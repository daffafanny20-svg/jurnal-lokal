from typing import Dict, Any, List

class QualityAssurance:
    @staticmethod
    def run_qa_check(project: Dict[str, Any], sections: List[Dict[str, Any]], sources: List[Dict[str, Any]]) -> Dict[str, Any]:
        warnings = []
        
        # Check prior research count for skripsi
        prior_sources = [s for s in sources if s.get("role") == "penelitian_terdahulu"]
        if project.get("doc_type") == "skripsi" and len(prior_sources) < 5:
            warnings.append(f"Jumlah Penelitian Terdahulu ({len(prior_sources)}) kurang dari minimum pedoman (minimal 5).")

        # Check placeholders or unverified items
        missing_pages = 0
        for sec in sections:
            content = sec.get("content_md", "")
            if "[hlm. ?]" in content:
                missing_pages += 1

        if missing_pages > 0:
            warnings.append(f"Terdapat {missing_pages} bagian yang memiliki [hlm. ?] halaman kutipan belum diisi.")

        return {
            "passed": len(warnings) == 0,
            "warnings": warnings,
            "prior_research_count": len(prior_sources)
        }
