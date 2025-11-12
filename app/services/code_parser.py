import ast
import re
from typing import Dict, List, Optional
import logging
from app.db.models import CodeFile, CodeAnalysis

logger = logging.getLogger(__name__)

class CodeParser:
    """Parser for analyzing code files and extracting features."""
    
    def __init__(self):
        self.supported_languages = ["Python", "JavaScript", "TypeScript", "Java", "Go"]
    
    def parse_file(self, code_file: CodeFile) -> Optional[CodeAnalysis]:
        """Parse a code file and return analysis."""
        try:
            if code_file.language not in self.supported_languages:
                logger.debug(f"Language {code_file.language} not supported for parsing")
                return None
            
            if not code_file.content:
                return None
            
            if code_file.language == "Python":
                return self._parse_python(code_file)
            elif code_file.language in ["JavaScript", "TypeScript"]:
                return self._parse_javascript(code_file)
            elif code_file.language == "Java":
                return self._parse_java(code_file)
            elif code_file.language == "Go":
                return self._parse_go(code_file)
            
            return None
            
        except Exception as e:
            logger.error(f"Error parsing file {code_file.path}: {e}")
            return None
    
    def _parse_python(self, code_file: CodeFile) -> Optional[CodeAnalysis]:
        """Parse Python code using AST."""
        try:
            tree = ast.parse(code_file.content)
            
            functions = []
            classes = []
            imports = []
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    func_info = {
                        "name": node.name,
                        "line": node.lineno,
                        "args": len(node.args.args),
                        "decorators": [d.id if isinstance(d, ast.Name) else "decorator" for d in node.decorator_list]
                    }
                    functions.append(func_info)
                
                elif isinstance(node, ast.ClassDef):
                    class_info = {
                        "name": node.name,
                        "line": node.lineno,
                        "bases": [b.id if isinstance(b, ast.Name) else "base" for b in node.bases],
                        "methods": len([n for n in node.body if isinstance(n, ast.FunctionDef)])
                    }
                    classes.append(class_info)
                
                elif isinstance(node, (ast.Import, ast.ImportFrom)):
                    if isinstance(node, ast.Import):
                        imports.extend([alias.name for alias in node.names])
                    else:
                        module = node.module or ""
                        imports.append(module)
            
            # Calculate complexity (simple metric)
            complexity = self._calculate_complexity_python(tree)
            
            # Extract patterns
            patterns = self._extract_patterns_python(code_file.content)
            
            # Create analysis
            analysis = CodeAnalysis(
                file_id=code_file.id,
                complexity=complexity,
                functions=functions,
                classes=classes,
                imports=list(set(imports)),
                patterns=patterns,
                metrics={
                    "total_lines": code_file.lines,
                    "function_count": len(functions),
                    "class_count": len(classes),
                    "import_count": len(set(imports))
                }
            )
            analysis.save()
            
            return analysis
            
        except SyntaxError as e:
            logger.warning(f"Syntax error in Python file {code_file.path}: {e}")
            return None
        except Exception as e:
            logger.error(f"Error parsing Python file {code_file.path}: {e}")
            return None
    
    def _parse_javascript(self, code_file: CodeFile) -> Optional[CodeAnalysis]:
        """Parse JavaScript/TypeScript code using regex patterns."""
        try:
            content = code_file.content
            functions = []
            classes = []
            imports = []
            
            # Extract functions
            func_pattern = r'(?:function\s+(\w+)|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\([^)]*\)\s*=>|(\w+)\s*:\s*(?:async\s*)?\([^)]*\)\s*=>)'
            for match in re.finditer(func_pattern, content):
                func_name = match.group(1) or match.group(2) or match.group(3) or "anonymous"
                line_num = content[:match.start()].count('\n') + 1
                functions.append({
                    "name": func_name,
                    "line": line_num,
                    "args": 0  # Simplified
                })
            
            # Extract classes
            class_pattern = r'class\s+(\w+)'
            for match in re.finditer(class_pattern, content):
                line_num = content[:match.start()].count('\n') + 1
                classes.append({
                    "name": match.group(1),
                    "line": line_num,
                    "methods": 0  # Simplified
                })
            
            # Extract imports
            import_patterns = [
                r'import\s+(?:.*?\s+from\s+)?[\'"]([^\'"]+)[\'"]',
                r'require\([\'"]([^\'"]+)[\'"]\)'
            ]
            for pattern in import_patterns:
                for match in re.finditer(pattern, content):
                    imports.append(match.group(1))
            
            complexity = self._calculate_complexity_js(content)
            patterns = self._extract_patterns_js(content)
            
            analysis = CodeAnalysis(
                file_id=code_file.id,
                complexity=complexity,
                functions=functions,
                classes=classes,
                imports=list(set(imports)),
                patterns=patterns,
                metrics={
                    "total_lines": code_file.lines,
                    "function_count": len(functions),
                    "class_count": len(classes),
                    "import_count": len(set(imports))
                }
            )
            analysis.save()
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error parsing JavaScript file {code_file.path}: {e}")
            return None
    
    def _parse_java(self, code_file: CodeFile) -> Optional[CodeAnalysis]:
        """Parse Java code using regex patterns."""
        try:
            content = code_file.content
            functions = []
            classes = []
            imports = []
            
            # Extract classes
            class_pattern = r'(?:public|private|protected)?\s*class\s+(\w+)'
            for match in re.finditer(class_pattern, content):
                line_num = content[:match.start()].count('\n') + 1
                classes.append({
                    "name": match.group(1),
                    "line": line_num,
                    "methods": 0
                })
            
            # Extract methods
            method_pattern = r'(?:public|private|protected)?\s*(?:\w+\s+)*(\w+)\s*\([^)]*\)\s*\{'
            for match in re.finditer(method_pattern, content):
                line_num = content[:match.start()].count('\n') + 1
                functions.append({
                    "name": match.group(1),
                    "line": line_num,
                    "args": 0
                })
            
            # Extract imports
            import_pattern = r'import\s+([\w.]+)'
            for match in re.finditer(import_pattern, content):
                imports.append(match.group(1))
            
            complexity = self._calculate_complexity_java(content)
            patterns = self._extract_patterns_java(content)
            
            analysis = CodeAnalysis(
                file_id=code_file.id,
                complexity=complexity,
                functions=functions,
                classes=classes,
                imports=list(set(imports)),
                patterns=patterns,
                metrics={
                    "total_lines": code_file.lines,
                    "function_count": len(functions),
                    "class_count": len(classes),
                    "import_count": len(set(imports))
                }
            )
            analysis.save()
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error parsing Java file {code_file.path}: {e}")
            return None
    
    def _parse_go(self, code_file: CodeFile) -> Optional[CodeAnalysis]:
        """Parse Go code using regex patterns."""
        try:
            content = code_file.content
            functions = []
            classes = []  # Go doesn't have classes, but has structs
            imports = []
            
            # Extract functions
            func_pattern = r'func\s+(?:\([^)]+\)\s+)?(\w+)\s*\([^)]*\)'
            for match in re.finditer(func_pattern, content):
                line_num = content[:match.start()].count('\n') + 1
                functions.append({
                    "name": match.group(1),
                    "line": line_num,
                    "args": 0
                })
            
            # Extract structs (Go's equivalent of classes)
            struct_pattern = r'type\s+(\w+)\s+struct'
            for match in re.finditer(struct_pattern, content):
                line_num = content[:match.start()].count('\n') + 1
                classes.append({
                    "name": match.group(1),
                    "line": line_num,
                    "methods": 0
                })
            
            # Extract imports
            import_pattern = r'import\s+(?:\([^)]+\)|[\'"]([^\'"]+)[\'"])'
            for match in re.finditer(import_pattern, content):
                if match.group(1):
                    imports.append(match.group(1))
            
            complexity = self._calculate_complexity_go(content)
            patterns = self._extract_patterns_go(content)
            
            analysis = CodeAnalysis(
                file_id=code_file.id,
                complexity=complexity,
                functions=functions,
                classes=classes,
                imports=list(set(imports)),
                patterns=patterns,
                metrics={
                    "total_lines": code_file.lines,
                    "function_count": len(functions),
                    "class_count": len(classes),
                    "import_count": len(set(imports))
                }
            )
            analysis.save()
            
            return analysis
            
        except Exception as e:
            logger.error(f"Error parsing Go file {code_file.path}: {e}")
            return None
    
    def _calculate_complexity_python(self, tree: ast.AST) -> float:
        """Calculate cyclomatic complexity for Python."""
        complexity = 1  # Base complexity
        for node in ast.walk(tree):
            if isinstance(node, (ast.If, ast.While, ast.For, ast.ExceptHandler)):
                complexity += 1
            elif isinstance(node, ast.BoolOp):
                complexity += len(node.values) - 1
        return complexity
    
    def _calculate_complexity_js(self, content: str) -> float:
        """Calculate complexity for JavaScript."""
        complexity = 1
        complexity += len(re.findall(r'\bif\s*\(', content))
        complexity += len(re.findall(r'\bwhile\s*\(', content))
        complexity += len(re.findall(r'\bfor\s*\(', content))
        complexity += len(re.findall(r'\bswitch\s*\(', content))
        complexity += len(re.findall(r'\bcatch\s*\(', content))
        return complexity
    
    def _calculate_complexity_java(self, content: str) -> float:
        """Calculate complexity for Java."""
        complexity = 1
        complexity += len(re.findall(r'\bif\s*\(', content))
        complexity += len(re.findall(r'\bwhile\s*\(', content))
        complexity += len(re.findall(r'\bfor\s*\(', content))
        complexity += len(re.findall(r'\bswitch\s*\(', content))
        complexity += len(re.findall(r'\bcatch\s*\(', content))
        return complexity
    
    def _calculate_complexity_go(self, content: str) -> float:
        """Calculate complexity for Go."""
        complexity = 1
        complexity += len(re.findall(r'\bif\s+', content))
        complexity += len(re.findall(r'\bfor\s+', content))
        complexity += len(re.findall(r'\bswitch\s+', content))
        complexity += len(re.findall(r'\bcase\s+', content))
        return complexity
    
    def _extract_patterns_python(self, content: str) -> List[str]:
        """Extract code patterns from Python."""
        patterns = []
        if re.search(r'@app\.(route|get|post)', content):
            patterns.append("flask")
        if re.search(r'from django', content):
            patterns.append("django")
        if re.search(r'async def|await ', content):
            patterns.append("async")
        if re.search(r'class.*\(.*Model\)', content):
            patterns.append("orm")
        return patterns
    
    def _extract_patterns_js(self, content: str) -> List[str]:
        """Extract code patterns from JavaScript."""
        patterns = []
        if re.search(r'require\([\'"]express[\'"]', content):
            patterns.append("express")
        if re.search(r'import.*from [\'"]react[\'"]', content):
            patterns.append("react")
        if re.search(r'async\s+\(|await\s+', content):
            patterns.append("async")
        return patterns
    
    def _extract_patterns_java(self, content: str) -> List[str]:
        """Extract code patterns from Java."""
        patterns = []
        if re.search(r'@RestController|@Controller', content):
            patterns.append("spring")
        if re.search(r'@Entity', content):
            patterns.append("jpa")
        return patterns
    
    def _extract_patterns_go(self, content: str) -> List[str]:
        """Extract code patterns from Go."""
        patterns = []
        if re.search(r'gin\.', content):
            patterns.append("gin")
        if re.search(r'goroutine|go\s+func', content):
            patterns.append("concurrent")
        return patterns

# Global instance
code_parser = CodeParser()

