#!/usr/bin/env bash
#
# App Deployment Verification Script
#
# This script verifies that all AWS infrastructure components have been
# deployed correctly for a given environment.
#
# Usage:
#   ./scripts/verify_deployment.sh [environment]
#
# Example:
#   ./scripts/verify_deployment.sh development
#

set -e  # Exit on error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Icons
CHECK_MARK="✅"
CROSS_MARK="❌"
WARNING="⚠️"
INFO="ℹ️"

# Environment
ENVIRONMENT="${1:-development}"
STACK_NAME="App-${ENVIRONMENT}"

# AWS CLI profile support - export to ensure all aws commands use it
if [[ -n "${AWS_PROFILE}" ]]; then
    export AWS_PROFILE
fi

# Counters
PASSED=0
FAILED=0
WARNINGS=0

# Output functions
print_header() {
    echo ""
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
    echo -e "${BLUE}  $1${NC}"
    echo -e "${BLUE}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
}

print_success() {
    echo -e "${GREEN}${CHECK_MARK} $1${NC}"
    ((PASSED++))
}

print_error() {
    echo -e "${RED}${CROSS_MARK} $1${NC}"
    ((FAILED++))
}

print_warning() {
    echo -e "${YELLOW}${WARNING} $1${NC}"
    ((WARNINGS++))
}

print_info() {
    echo -e "${BLUE}${INFO} $1${NC}"
}

# Check if AWS CLI is installed and configured
check_prerequisites() {
    print_header "Checking Prerequisites"

    if ! command -v aws &> /dev/null; then
        print_error "AWS CLI not found. Please install it first."
        exit 1
    fi
    print_success "AWS CLI is installed"

    if ! command -v jq &> /dev/null; then
        print_warning "jq not found. Some checks will be limited. Install with: brew install jq"
    else
        print_success "jq is installed"
    fi

    # Check AWS credentials
    if ! aws sts get-caller-identity &> /dev/null; then
        print_error "AWS credentials not configured. Run 'aws configure' first."
        exit 1
    fi

    ACCOUNT_ID=$(aws sts get-caller-identity --query 'Account' --output text)
    AWS_REGION=$(aws configure get region || echo "us-east-1")

    print_success "AWS credentials configured"
    print_info "Account: ${ACCOUNT_ID}"
    print_info "Region: ${AWS_REGION}"
    print_info "Environment: ${ENVIRONMENT}"
}

# Check CloudFormation stack status
check_stack_status() {
    print_header "1. CloudFormation Stack Status"

    STACK_STATUS=$(aws cloudformation describe-stacks \
        --stack-name "${STACK_NAME}" \
        --query 'Stacks[0].StackStatus' \
        --output text 2>/dev/null || echo "NOT_FOUND")

    if [[ "$STACK_STATUS" == "NOT_FOUND" ]]; then
        print_error "Stack ${STACK_NAME} not found"
        return 1
    elif [[ "$STACK_STATUS" == "CREATE_COMPLETE" ]] || [[ "$STACK_STATUS" == "UPDATE_COMPLETE" ]]; then
        print_success "Stack status: ${STACK_STATUS}"
    elif [[ "$STACK_STATUS" == *"IN_PROGRESS"* ]]; then
        print_warning "Stack status: ${STACK_STATUS} (deployment in progress)"
    else
        print_error "Stack status: ${STACK_STATUS}"
        return 1
    fi

    # Get stack outputs
    STACK_OUTPUTS=$(aws cloudformation describe-stacks \
        --stack-name "${STACK_NAME}" \
        --query 'Stacks[0].Outputs' \
        --output json 2>/dev/null || echo "[]")

    if command -v jq &> /dev/null; then
        OUTPUT_COUNT=$(echo "$STACK_OUTPUTS" | jq 'length')
        print_info "Stack has ${OUTPUT_COUNT} outputs"
    fi
}

# Get stack output value
get_output() {
    local output_key=$1
    aws cloudformation describe-stacks \
        --stack-name "${STACK_NAME}" \
        --query "Stacks[0].Outputs[?OutputKey=='${output_key}'].OutputValue" \
        --output text 2>/dev/null || echo ""
}

# Check VPC and networking
check_networking() {
    print_header "2. Networking (VPC, Subnets, Security Groups)"

    VPC_ID=$(aws ec2 describe-vpcs \
        --filters "Name=tag:Name,Values=app-${ENVIRONMENT}-*" \
        --query 'Vpcs[0].VpcId' \
        --output text 2>/dev/null)

    if [[ -z "$VPC_ID" ]] || [[ "$VPC_ID" == "None" ]]; then
        print_error "VPC not found"
        return 1
    fi
    print_success "VPC found: ${VPC_ID}"

    # Check subnets
    SUBNET_COUNT=$(aws ec2 describe-subnets \
        --filters "Name=vpc-id,Values=${VPC_ID}" \
        --query 'length(Subnets)' \
        --output text 2>/dev/null)

    if [[ "$SUBNET_COUNT" -ge 2 ]]; then
        print_success "Subnets: ${SUBNET_COUNT} subnets found"
    else
        print_error "Subnets: Expected at least 2, found ${SUBNET_COUNT}"
    fi

    # Check security groups
    SG_COUNT=$(aws ec2 describe-security-groups \
        --filters "Name=vpc-id,Values=${VPC_ID}" "Name=tag:aws:cloudformation:stack-name,Values=${STACK_NAME}" \
        --query 'length(SecurityGroups)' \
        --output text 2>/dev/null)

    print_info "Security Groups: ${SG_COUNT} found"
}

# Check RDS database
check_database() {
    print_header "3. Database (RDS PostgreSQL)"

    DB_IDENTIFIER="app-${ENVIRONMENT}-db"

    DB_STATUS=$(aws rds describe-db-instances \
        --db-instance-identifier "${DB_IDENTIFIER}" \
        --query 'DBInstances[0].DBInstanceStatus' \
        --output text 2>/dev/null || echo "NOT_FOUND")

    if [[ "$DB_STATUS" == "NOT_FOUND" ]]; then
        print_error "RDS instance not found: ${DB_IDENTIFIER}"
        return 1
    elif [[ "$DB_STATUS" == "available" ]]; then
        print_success "RDS instance status: ${DB_STATUS}"
    else
        print_warning "RDS instance status: ${DB_STATUS}"
    fi

    # Get database details
    DB_DETAILS=$(aws rds describe-db-instances \
        --db-instance-identifier "${DB_IDENTIFIER}" \
        --query 'DBInstances[0].[Engine,DBInstanceClass,AllocatedStorage,PubliclyAccessible,Endpoint.Address]' \
        --output text 2>/dev/null)

    if [[ -n "$DB_DETAILS" ]]; then
        DB_ENGINE=$(echo "$DB_DETAILS" | awk '{print $1}')
        DB_CLASS=$(echo "$DB_DETAILS" | awk '{print $2}')
        DB_STORAGE=$(echo "$DB_DETAILS" | awk '{print $3}')
        DB_PUBLIC=$(echo "$DB_DETAILS" | awk '{print $4}')
        DB_ENDPOINT=$(echo "$DB_DETAILS" | awk '{print $5}')

        print_info "Engine: ${DB_ENGINE}"
        print_info "Instance Class: ${DB_CLASS}"
        print_info "Storage: ${DB_STORAGE} GB"
        print_info "Publicly Accessible: ${DB_PUBLIC}"
        print_info "Endpoint: ${DB_ENDPOINT}"
    fi

    # Check if database credentials secret exists
    SECRET_ARN=$(get_output "DatabaseSecretArn")
    if [[ -n "$SECRET_ARN" ]]; then
        SECRET_STATUS=$(aws secretsmanager describe-secret \
            --secret-id "${SECRET_ARN}" \
            --query 'Name' \
            --output text 2>/dev/null || echo "NOT_FOUND")

        if [[ "$SECRET_STATUS" != "NOT_FOUND" ]]; then
            print_success "Database credentials secret exists"
        else
            print_error "Database credentials secret not found"
        fi
    fi
}

# Check Cognito User Pool
check_cognito() {
    print_header "4. Authentication (Cognito User Pool)"

    USER_POOL_ID=$(get_output "UserPoolId")

    if [[ -z "$USER_POOL_ID" ]]; then
        print_error "User Pool ID not found in stack outputs"
        return 1
    fi

    POOL_STATUS=$(aws cognito-idp describe-user-pool \
        --user-pool-id "${USER_POOL_ID}" \
        --query 'UserPool.Status' \
        --output text 2>/dev/null || echo "NOT_FOUND")

    if [[ "$POOL_STATUS" == "NOT_FOUND" ]]; then
        print_error "User Pool not found: ${USER_POOL_ID}"
        return 1
    elif [[ "$POOL_STATUS" == "Enabled" ]]; then
        print_success "User Pool status: ${POOL_STATUS}"
        print_info "User Pool ID: ${USER_POOL_ID}"
    else
        print_error "User Pool status: ${POOL_STATUS}"
    fi

    # Check App Client
    APP_CLIENT_ID=$(get_output "AppClientId")
    if [[ -n "$APP_CLIENT_ID" ]]; then
        print_success "App Client ID: ${APP_CLIENT_ID}"
    else
        print_warning "App Client ID not found in stack outputs"
    fi
}

# Check Lambda functions
check_lambda_functions() {
    print_header "5. Compute (Lambda Functions)"

    EXPECTED_FUNCTIONS=(
        "app-${ENVIRONMENT}-api"
        "app-${ENVIRONMENT}-email"
        "app-${ENVIRONMENT}-audit"
        "app-${ENVIRONMENT}-session-revocation"
    )

    for FUNC_NAME in "${EXPECTED_FUNCTIONS[@]}"; do
        FUNC_STATUS=$(aws lambda get-function \
            --function-name "${FUNC_NAME}" \
            --query 'Configuration.State' \
            --output text 2>/dev/null || echo "NOT_FOUND")

        if [[ "$FUNC_STATUS" == "NOT_FOUND" ]]; then
            print_error "Lambda not found: ${FUNC_NAME}"
        elif [[ "$FUNC_STATUS" == "Active" ]]; then
            print_success "Lambda active: ${FUNC_NAME}"

            # Check if layer is attached
            LAYER_ARN=$(aws lambda get-function \
                --function-name "${FUNC_NAME}" \
                --query 'Configuration.Layers[0].Arn' \
                --output text 2>/dev/null)

            if [[ -n "$LAYER_ARN" ]] && [[ "$LAYER_ARN" != "None" ]]; then
                print_info "  Layer attached: ${LAYER_ARN##*/}"
            else
                print_warning "  No layer attached"
            fi
        else
            print_warning "Lambda status: ${FUNC_STATUS} - ${FUNC_NAME}"
        fi
    done
}

# Check API Gateway
check_api_gateway() {
    print_header "6. API Gateway"

    API_ENDPOINT=$(get_output "ApiEndpointOutput")

    if [[ -z "$API_ENDPOINT" ]]; then
        print_error "API endpoint not found in stack outputs"
        return 1
    fi

    print_success "API endpoint: ${API_ENDPOINT}"

    # Try to reach the API (health check endpoint if it exists)
    if command -v curl &> /dev/null; then
        HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" "${API_ENDPOINT}/health" 2>/dev/null || echo "000")

        if [[ "$HTTP_CODE" == "200" ]]; then
            print_success "API health check: 200 OK"
        elif [[ "$HTTP_CODE" == "404" ]]; then
            print_info "API reachable (404 - health endpoint may not be implemented)"
        elif [[ "$HTTP_CODE" == "000" ]]; then
            print_warning "API not reachable (connection failed)"
        else
            print_warning "API health check: HTTP ${HTTP_CODE}"
        fi
    fi
}

# Check EventBridge
check_eventbridge() {
    print_header "7. Event-Driven Architecture (EventBridge)"

    EVENT_BUS_NAME="app-${ENVIRONMENT}-events"

    BUS_STATUS=$(aws events describe-event-bus \
        --name "${EVENT_BUS_NAME}" \
        --query 'Name' \
        --output text 2>/dev/null || echo "NOT_FOUND")

    if [[ "$BUS_STATUS" == "NOT_FOUND" ]]; then
        print_error "EventBridge bus not found: ${EVENT_BUS_NAME}"
        return 1
    fi

    print_success "EventBridge bus: ${EVENT_BUS_NAME}"

    # Check rules
    RULE_COUNT=$(aws events list-rules \
        --event-bus-name "${EVENT_BUS_NAME}" \
        --query 'length(Rules)' \
        --output text 2>/dev/null || echo "0")

    ENABLED_RULES=$(aws events list-rules \
        --event-bus-name "${EVENT_BUS_NAME}" \
        --query 'Rules[?State==`ENABLED`] | length(@)' \
        --output text 2>/dev/null || echo "0")

    if [[ "$ENABLED_RULES" -gt 0 ]]; then
        print_success "EventBridge rules: ${ENABLED_RULES}/${RULE_COUNT} enabled"
    else
        print_error "No enabled EventBridge rules found"
    fi
}

# Check CloudWatch Logs
check_cloudwatch_logs() {
    print_header "8. Logging (CloudWatch)"

    LOG_GROUP_PREFIX="/aws/lambda/app-${ENVIRONMENT}"

    LOG_GROUPS=$(aws logs describe-log-groups \
        --log-group-name-prefix "${LOG_GROUP_PREFIX}" \
        --query 'logGroups[*].[logGroupName,retentionInDays]' \
        --output text 2>/dev/null)

    if [[ -z "$LOG_GROUPS" ]]; then
        print_error "No log groups found with prefix: ${LOG_GROUP_PREFIX}"
        return 1
    fi

    LOG_GROUP_COUNT=$(echo "$LOG_GROUPS" | wc -l | tr -d ' ')
    print_success "Log groups found: ${LOG_GROUP_COUNT}"

    while IFS=$'\t' read -r log_group retention; do
        print_info "  ${log_group##*/} (retention: ${retention} days)"
    done <<< "$LOG_GROUPS"
}

# Check SSM parameters
check_ssm_parameters() {
    print_header "9. SSM Parameters"

    LAYER_ARN_PARAM="/app/${ENVIRONMENT}/backend-layer-arn"

    LAYER_ARN=$(aws ssm get-parameter \
        --name "${LAYER_ARN_PARAM}" \
        --query 'Parameter.Value' \
        --output text 2>/dev/null || echo "NOT_FOUND")

    if [[ "$LAYER_ARN" == "NOT_FOUND" ]]; then
        print_error "Backend layer ARN not found in SSM: ${LAYER_ARN_PARAM}"
    else
        print_success "Backend layer ARN: ${LAYER_ARN##*/}"
        print_info "  Full ARN: ${LAYER_ARN}"
    fi
}

# Generate summary
print_summary() {
    print_header "Verification Summary"

    echo ""
    echo -e "Environment: ${BLUE}${ENVIRONMENT}${NC}"
    echo -e "Stack: ${BLUE}${STACK_NAME}${NC}"
    echo ""
    echo -e "${GREEN}Passed:   ${PASSED}${NC}"
    echo -e "${YELLOW}Warnings: ${WARNINGS}${NC}"
    echo -e "${RED}Failed:   ${FAILED}${NC}"
    echo ""

    if [[ $FAILED -eq 0 ]]; then
        echo -e "${GREEN}${CHECK_MARK} All critical checks passed!${NC}"
        echo ""
        return 0
    else
        echo -e "${RED}${CROSS_MARK} Some checks failed. Please review the output above.${NC}"
        echo ""
        return 1
    fi
}

# Main execution
main() {
    echo ""
    echo -e "${BLUE}╔════════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${BLUE}║  App Deployment Verification                           ║${NC}"
    echo -e "${BLUE}╚════════════════════════════════════════════════════════════════╝${NC}"

    check_prerequisites
    check_stack_status || exit 1
    check_networking
    check_database
    check_cognito
    check_lambda_functions
    check_api_gateway
    check_eventbridge
    check_cloudwatch_logs
    check_ssm_parameters

    print_summary
    exit $?
}

# Run main function
main "$@"
