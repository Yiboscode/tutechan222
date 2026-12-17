package cn.jianyun.mall.work;

import java.util.*;

/** Only these fixed identifiers can occur in BPMN. Clients can never submit XML or expressions. */
final class ApprovalTemplate {
    static final List<String> KINDS=List.of("leave","expenses","purchase","contracts","seal","trip","outing");
    static final List<String> EXTRA=List.of("hr","buyer","legal","risk","finance");

    static List<String> merge(List<String> required,List<String> additional) {
        if(required.isEmpty() || !"manager".equals(required.get(0)) || !WorkPolicy.REVIEW.containsAll(required)
                || !EXTRA.containsAll(additional) || new HashSet<>(additional).size()!=additional.size())
            throw new IllegalArgumentException("Unknown approval role");
        var result=new ArrayList<>(List.of("manager"));
        for(var role:additional) if(!required.contains(role)) result.add(role);
        result.addAll(required.subList(1,required.size()));
        return List.copyOf(result);
    }

    record Definition(String key,String xml) {}
    static Definition create(String first,List<String> route) {
        var stages=new ArrayList<>(route);
        if("budget".equals(first)) stages.add(0,first);
        if(stages.isEmpty() || !stages.get(0).equals(first) || !WorkPolicy.REVIEW.containsAll(stages)
                || new HashSet<>(stages).size()!=stages.size()) throw new IllegalArgumentException("Invalid approval chain");
        String key="ly_v1_"+String.join("_",stages);
        var xml=new StringBuilder("""
            <?xml version="1.0" encoding="UTF-8"?>
            <definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"
              xmlns:flowable="http://flowable.org/bpmn" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
              targetNamespace="https://liyun.example/approval">
              <process id="%s" name="澧沄珍品业务审批" isExecutable="true">
                <startEvent id="start"/>
                <sequenceFlow id="enter" sourceRef="start" targetRef="%s"/>
            """.formatted(key,first));
        for(int i=0;i<stages.size();i++){
            String role=stages.get(i);
            String next=i+1<stages.size()?stages.get(i+1):"end";
            xml.append("""
                  <userTask id="%1$s" name="%1$s" flowable:candidateGroups="%1$s"/>
                  <sequenceFlow id="after_%1$s" sourceRef="%1$s" targetRef="gate_%1$s"/>
                  <exclusiveGateway id="gate_%1$s" default="close_%1$s"/>
                  <sequenceFlow id="ok_%1$s" sourceRef="gate_%1$s" targetRef="%2$s">
                    <conditionExpression xsi:type="tFormalExpression">${decision == 'approve'}</conditionExpression>
                  </sequenceFlow>
                  <sequenceFlow id="back_%1$s" sourceRef="gate_%1$s" targetRef="revision">
                    <conditionExpression xsi:type="tFormalExpression">${decision == 'return'}</conditionExpression>
                  </sequenceFlow>
                  <sequenceFlow id="close_%1$s" sourceRef="gate_%1$s" targetRef="end"/>
                """.formatted(role,next));
        }
        // A correction can change required sign-offs. Its next round has a new process, linked by business key.
        xml.append("""
                <userTask id="revision" name="申请人补件"/>
                <sequenceFlow id="corrected" sourceRef="revision" targetRef="end"/>
                <endEvent id="end"/>
              </process>
            </definitions>
            """);
        return new Definition(key,xml.toString());
    }

    private ApprovalTemplate() {}
}
