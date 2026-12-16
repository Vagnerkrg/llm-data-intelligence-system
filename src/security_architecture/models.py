BOUNDARIES = ("authentication","authorization","access_control","input_security",
 "secrets_management","data_protection","audit","tool_governance",
 "cognitive_governance","security_observability")
RELATIONS = ("api","agent_runtime","observability","memory","knowledge",
 "cognitive_learning","autonomous_evolution")
PRINCIPLES = ("security_by_design","least_privilege","defense_in_depth","fail_secure",
 "zero_implicit_privilege","explicit_access_policies","externalized_secrets",
 "sensitive_data_minimization","secure_logging","auditable_operations",
 "traceable_security_events","explicit_tool_permissions","controlled_cognitive_actions",
 "controlled_evolution_actions","independent_from_business_logic","observable_decisions")
POLICIES = ("secrets","sensitive_data","secure_logging","audit","retention","access",
 "tool_execution","cognitive_operations","autonomous_evolution","security_events",
 "failure_handling","secure_configuration","ui_preparation","deployment_preparation",
 "v129_compatibility")
CATEGORIES = {"boundary": BOUNDARIES, "relation": RELATIONS,
              "principle": PRINCIPLES, "policy": POLICIES}
SECRET_HINTS = ("secret_value","password","passwd","token","api_key","private_key",
 "credential_value","access_key")
