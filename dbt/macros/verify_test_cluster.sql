{% macro verify_test_cluster() %}
do $guard$
begin
    if current_database() <> 'banking_dw_test' or current_user <> 'banking_test'
       or (select system_identifier::text from pg_control_system())
           <> '{{ env_var("BANKING_DBT_CLUSTER") }}'
    then
        raise exception 'Unexpected dbt test database, role or cluster';
    end if;
end
$guard$
{% endmacro %}
