class MembersController < ApplicationController
  def show
    @member = Member.includes(:visit_logs).find_by(id: params[:id])
    return render_member_not_found unless @member

    @visit_logs = @member.visit_logs.sort_by { |log| [log.visited_at, log.id] }.reverse
    @latest_visit_today = @visit_logs.find do |log|
      log.visited_at.in_time_zone.to_date == Time.zone.today
    end

    respond_to do |format|
      format.html
      format.json do
        render json: member_payload(@member, @visit_logs, @latest_visit_today)
      end
    end
  end

  def create_visit_log
    member = Member.find_by(id: params[:member_id])
    return render json: { error: "member_not_found" }, status: :not_found unless member

    attrs = visit_log_params
    attrs[:visited_at] = Time.zone.now if attrs[:visited_at].blank?

    visit_log = nil
    saved = false
    member.with_lock do
      visit_log = member.visit_logs.build(attrs)
      saved = visit_log.save
    end

    if saved
      render json: serialize_log(visit_log), status: :created
    else
      render json: {
        error: "validation_failed",
        details: visit_log.errors.full_messages
      }, status: 422
    end
  rescue ActiveRecord::RecordNotUnique
    render json: { error: "duplicate_visit_log" }, status: 422
  end

  private

  def visit_log_params
    params.fetch(:visit_log, ActionController::Parameters.new).permit(:source, :visited_at)
  end

  def member_payload(member, logs, latest_today)
    {
      id: member.id,
      name: member.name,
      member_code: member.member_code,
      visit_logs: logs.map { |log| serialize_log(log) },
      latest_visit_today: latest_today ? serialize_log(latest_today) : nil
    }
  end

  def serialize_log(log)
    {
      id: log.id,
      member_id: log.member_id,
      source: log.source,
      visited_at: log.visited_at.utc.iso8601
    }
  end

  def render_member_not_found
    respond_to do |format|
      format.html { render plain: "Not Found", status: :not_found }
      format.json { render json: { error: "member_not_found" }, status: :not_found }
    end
  end
end
