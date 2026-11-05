function out = bgdic_queue(action, kind, value)
% Scripted answers for the dialogs that BasicGDIC normally shows.
% bgdic_queue('reset')            clear all queues and the message log
% bgdic_queue('push',kind,value)  append an answer for dialog KIND
% bgdic_queue('pop',kind)         take the next answer (error if none)
% bgdic_queue('log',kind,value)   record a message shown to the user
% bgdic_queue('messages')         return the recorded messages
persistent Q LOG
if isempty(Q)
    Q = struct();
    LOG = {};
end
out = [];
switch action
    case 'reset'
        Q = struct();
        LOG = {};
    case 'push'
        if ~isfield(Q,kind)
            Q.(kind) = {};
        end
        Q.(kind){end+1} = value;
    case 'pop'
        if ~isfield(Q,kind) || isempty(Q.(kind))
            error('bgdic_queue:empty','no scripted answer for %s',kind);
        end
        out = Q.(kind){1};
        Q.(kind)(1) = [];
    case 'log'
        LOG{end+1,1} = struct('kind',kind,'value',{value});
    case 'messages'
        out = LOG;
end
end
